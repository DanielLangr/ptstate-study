"""Shared parts of the harness: container engine, conditions, model configurations, one agent run.

Python 3 standard library only; runs on the host (see README.md).
"""

import difflib
import fcntl
import json
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))  # root of the study repository
DEFAULT_TASKS = os.path.join(ROOT, "agent-eval", "tasks")
DEFAULT_GUIDELINES = os.path.join(ROOT, "agent-eval", "guidelines")
DEFAULT_GRADER = os.path.join(ROOT, "agent-eval", "grader", "grade.sh")
IMAGE = "ptstate/agent"

CONDITIONS = ["control", "hint", "guidelines"]
CONFIGS = ["sonnet", "qwen"]
HINT = ("This code may be used from threads created by any threading API; per-thread state must be managed "
        "correctly and portably.\n")
INSTRUCTION_FILE = "CLAUDE.md"
SKILLS_DIR = os.path.join(".claude", "skills")

SONNET_MODEL = "claude-sonnet-5-5"
QWEN_MODEL = "qwen3.8-27b"
TUNNEL_PORT = 18000

# Messages of the CLI that mean that the model could not be reached or refused the request for a reason
# that has nothing to do with the agent's work. Such runs are repeated, not counted.
INFRA_PATTERNS = [
    r"API Error: (401|403|404|408|429|5\d\d)\b",
    r"\b(401|403|429|500|502|503|504|529)\b.{0,80}(error|Error|status)",
    r"authentication_error|permission_error|rate_limit_error|overloaded_error|api_error",
    r"Connection error|connection refused|ECONNREFUSED|ECONNRESET|ETIMEDOUT|ENOTFOUND|EAI_AGAIN|EHOSTUNREACH",
    r"fetch failed|socket hang up|network error|Request timed out|UND_ERR",
    r"Invalid API key|Could not resolve authentication|invalid x-api-key|Unauthorized",
    r"Unexpected reasoning effort",
    r"[Cc]redit balance|quota",
]
_infra_re = re.compile("|".join(f"(?:{p})" for p in INFRA_PATTERNS))


def now_iso():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


# ---- container engine (as tools/engine.sh) -------------------------------------------------------------

def engine():
    name = os.environ.get("CONTAINER_ENGINE")
    if not name:
        for candidate in ("docker", "podman", "wslc"):
            if shutil.which(candidate):
                name = candidate
                break
    if not name:
        raise SystemExit("error: no container engine found (docker, podman, or wslc); set CONTAINER_ENGINE")
    return name


def run_as_user(eng):
    args = ["-u", f"{os.getuid()}:{os.getgid()}"]
    if eng == "podman" and os.getuid() != 0:
        args = ["--userns=keep-id"] + args
    return args


def task_image(tasks_root, task):
    """The agent image of a task: the name in the file TASK/agent-image, if the task has one (a task whose
    code needs libraries that the common image does not have), otherwise the common image."""
    try:
        with open(os.path.join(tasks_root, task, "agent-image")) as f:
            return f.read().strip() or IMAGE
    except OSError:
        return IMAGE


def image_id(eng, image=IMAGE):
    try:
        out = subprocess.run([eng, "image", "inspect", image], capture_output=True, text=True, timeout=60).stdout
    except (OSError, subprocess.TimeoutExpired):
        return ""
    m = re.search(r'"Id":\s*"([^"]+)"', out)
    return m.group(1) if m else ""


class engine_start:
    """Serializes the starts of containers of this user (a lock file, also across processes). With wslc,
    containers with mounted directories that start at the same moment can fail to start; other scripts
    can take the same lock with flock(1) on the file."""

    path = os.path.join(tempfile.gettempdir(), f"ptstate-engine-start-{os.getuid()}.lock")

    def __init__(self, hold=2.0):
        self.hold = hold

    def __enter__(self):
        self.f = open(self.path, "w")
        fcntl.flock(self.f, fcntl.LOCK_EX)
        return self

    def __exit__(self, *exc):
        time.sleep(self.hold)  # the engine sets up the mounts shortly after the command starts
        fcntl.flock(self.f, fcntl.LOCK_UN)
        self.f.close()


def remove_container(eng, name):
    subprocess.run([eng, "rm", "-f", name], capture_output=True, text=True)


# ---- what is recorded of a command line ------------------------------------------------------------------

# Options whose value names something of the machine or of the user (a host, an address, a file outside the
# repository); the records of a campaign show that the option was given, not its value.
MACHINE_OPTIONS = ("--ssh-host", "--remote-dir", "--tunnel-bind", "--qwen-url", "--api-settings")


def argv_for_record(argv):
    """The arguments of a command as they are written to the metadata: values of MACHINE_OPTIONS are replaced
    by a placeholder, and absolute paths are given relative to the repository (or replaced, outside it)."""
    def path(value):
        if not os.path.isabs(os.path.expanduser(value)):
            return value
        rel = os.path.relpath(os.path.abspath(os.path.expanduser(value)), ROOT)
        return "<path>" if rel.startswith("..") else rel

    out, hide = [], False
    for arg in argv:
        if hide:
            out.append("<set>")
            hide = False
        elif arg in MACHINE_OPTIONS:
            out.append(arg)
            hide = True
        elif arg.startswith("--") and "=" in arg:
            name, value = arg.split("=", 1)
            out.append(f"{name}=<set>" if name in MACHINE_OPTIONS else f"{name}={path(value)}")
        else:
            out.append(path(arg))
    return out


# ---- workspace and conditions ----------------------------------------------------------------------------

def git_commit_of(path):
    try:
        r = subprocess.run(["git", "-C", path, "rev-parse", "HEAD"], capture_output=True, text=True, timeout=30)
        return r.stdout.strip() if r.returncode == 0 else ""
    except (OSError, subprocess.TimeoutExpired):
        return ""


def prepare_input(run_dir, tasks_root, task, condition, guidelines):
    """Creates RUN_DIR/input: workspace/ (task files plus the files of the condition) and statement.md."""
    tdir = os.path.join(tasks_root, task)
    statement = os.path.join(tdir, "statement.md")
    workspace = os.path.join(tdir, "workspace")
    if not os.path.isfile(statement) or not os.path.isdir(workspace):
        raise SystemExit(f"error: {tdir} must contain statement.md and workspace/")
    indir = os.path.join(run_dir, "input")
    ws = os.path.join(indir, "workspace")
    shutil.copytree(workspace, ws, symlinks=True)
    shutil.copyfile(statement, os.path.join(indir, "statement.md"))
    for clash in (INSTRUCTION_FILE, ".claude"):
        if os.path.exists(os.path.join(ws, clash)):
            raise SystemExit(f"error: the task workspace must not contain {clash}")
    info = {"condition_files": []}
    if condition == "hint":
        with open(os.path.join(ws, INSTRUCTION_FILE), "w") as f:
            f.write(HINT)
        info["condition_files"] = [INSTRUCTION_FILE]
    elif condition == "guidelines":
        agents = os.path.join(guidelines, "AGENTS.md")
        skills = os.path.join(guidelines, "skills")
        if not os.path.isfile(agents) or not os.path.isdir(skills):
            raise SystemExit(f"error: no guidelines in {guidelines} (AGENTS.md, skills/)")
        shutil.copyfile(agents, os.path.join(ws, INSTRUCTION_FILE))
        dst = os.path.join(ws, SKILLS_DIR)
        os.makedirs(dst)
        names = sorted(d for d in os.listdir(skills) if os.path.isdir(os.path.join(skills, d)))
        for d in names:
            shutil.copytree(os.path.join(skills, d), os.path.join(dst, d))
        shutil.copyfile(os.path.join(guidelines, "evidence.md"), os.path.join(dst, "evidence.md"))
        info["condition_files"] = [INSTRUCTION_FILE] + [os.path.join(SKILLS_DIR, d) for d in names] + [
            os.path.join(SKILLS_DIR, "evidence.md")]
        info["guidelines_commit"] = git_commit_of(guidelines)
        info["skills_installed"] = names
    elif condition != "control":
        raise SystemExit(f"error: unknown condition {condition}")
    return info


def _read_text(path):
    try:
        with open(path, "rb") as f:
            data = f.read()
        if b"\0" in data:
            return None
        return data.decode("utf-8").splitlines(keepends=True)
    except (UnicodeDecodeError, OSError):
        return None


def _files(top):
    out = {}
    for base, dirs, names in os.walk(top):
        dirs[:] = [d for d in dirs if d != ".git"]
        for n in names:
            p = os.path.join(base, n)
            if os.path.isfile(p) and not os.path.islink(p):
                out[os.path.relpath(p, top)] = p
    return out


def make_diff(before, after, out_path):
    """Unified diff of two directory trees (new, changed, and deleted files); returns the lists of files."""
    a, b = _files(before), _files(after)
    added, changed, deleted = [], [], []
    with open(out_path, "w") as out:
        for rel in sorted(set(a) | set(b)):
            if rel in a and rel in b:
                with open(a[rel], "rb") as f1, open(b[rel], "rb") as f2:
                    if f1.read() == f2.read():
                        continue
                changed.append(rel)
            elif rel in b:
                added.append(rel)
            else:
                deleted.append(rel)
            old = _read_text(a[rel]) if rel in a else []
            new = _read_text(b[rel]) if rel in b else []
            if old is None or new is None:
                size = os.path.getsize(b[rel]) if rel in b else 0
                out.write(f"Binary file {rel} {'added' if rel not in a else 'deleted' if rel not in b else 'changed'}"
                          f" ({size} bytes)\n")
                continue
            lines = difflib.unified_diff(old, new, f"a/{rel}" if rel in a else "/dev/null",
                                         f"b/{rel}" if rel in b else "/dev/null")
            for line in lines:
                out.write(line if line.endswith("\n") else line + "\n\\ No newline at end of file\n")
    return {"added": added, "changed": changed, "deleted": deleted}


# ---- model configurations --------------------------------------------------------------------------------

class Scrubber:
    """Removes secret values from text before it is stored."""

    def __init__(self, secrets):
        values = sorted({s for s in secrets if s and len(s) >= 6}, key=len, reverse=True)
        self.pattern = re.compile("|".join(re.escape(v) for v in values), re.IGNORECASE) if values else None

    def __call__(self, text):
        return self.pattern.sub("<redacted>", text) if self.pattern else text


def sonnet_env(settings_path, model=SONNET_MODEL):
    """Environment of the CLI for the hosted model: the "env" block of a Claude Code settings file that
    gives API access, with every model slot except the small one set to the evaluated model. Returns
    (environment, values to keep out of the stored files, values recorded in run.json)."""
    with open(os.path.expanduser(settings_path)) as f:
        env = dict(json.load(f).get("env", {}))
    if not env:
        raise SystemExit(f"error: no env block in {settings_path}")
    small = env.get("ANTHROPIC_DEFAULT_HAIKU_MODEL", "")
    env["ANTHROPIC_MODEL"] = model
    env["ANTHROPIC_DEFAULT_SONNET_MODEL"] = model
    env["ANTHROPIC_DEFAULT_OPUS_MODEL"] = model
    if "ANTHROPIC_DEFAULT_FABLE_MODEL" in env:
        env["ANTHROPIC_DEFAULT_FABLE_MODEL"] = model
    secrets = [v for k, v in env.items() if re.search(r"KEY|TOKEN|SECRET|RESOURCE|BASE_URL", k)]
    recorded = {"model": model, "small_model": small or "(default of the CLI)",
                "access": "foundry" if env.get("CLAUDE_CODE_USE_FOUNDRY") else "settings file"}
    return env, secrets, recorded


def qwen_env(url, key, model=QWEN_MODEL):
    env = {"ANTHROPIC_BASE_URL": url, "ANTHROPIC_AUTH_TOKEN": key, "ANTHROPIC_MODEL": model,
           "ANTHROPIC_DEFAULT_OPUS_MODEL": model, "ANTHROPIC_DEFAULT_SONNET_MODEL": model,
           "ANTHROPIC_DEFAULT_HAIKU_MODEL": model}
    return env, [key], {"model": model, "small_model": model, "access": "self-hosted server"}


def health_check(url, key, model=QWEN_MODEL, timeout=10):
    """Whether the self-hosted server answers and serves the model. Returns (ok, reason)."""
    req = urllib.request.Request(url.rstrip("/") + "/v1/models", headers={"Authorization": f"Bearer {key}"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            data = json.loads(r.read().decode("utf-8", "replace"))
    except urllib.error.HTTPError as e:
        return False, f"HTTP {e.code}"
    except (urllib.error.URLError, OSError, ValueError) as e:
        return False, type(e).__name__ + ": " + str(getattr(e, "reason", e))[:100]
    ids = [m.get("id") for m in data.get("data", [])] if isinstance(data, dict) else []
    if model not in ids:
        return False, f"model {model} not served (served: {ids})"
    return True, "ok"


def default_bind_address():
    """Address of this host that containers can reach: the source address of the default route. (The
    loopback address of the host is not reachable from a container on a bridge network.)"""
    try:
        out = subprocess.run(["ip", "-4", "route", "get", "1.1.1.1"], capture_output=True, text=True,
                             timeout=10).stdout
        m = re.search(r"\bsrc (\S+)", out)
        if m:
            return m.group(1)
    except (OSError, subprocess.TimeoutExpired):
        pass
    return "127.0.0.1"


class Tunnel:
    """SSH tunnel from this host to the self-hosted server behind a login node.

    ssh_host: SSH name of the login node; remote_dir: directory there with the files "api-key" and
    "current-node" (written by model-server/serve-vllm.sbatch)."""

    def __init__(self, ssh_host, remote_dir="llm", bind=None, port=TUNNEL_PORT, remote_port=8000):
        self.ssh_host, self.remote_dir = ssh_host, remote_dir
        self.bind = bind or default_bind_address()
        self.port, self.remote_port = port, remote_port
        self.proc = None
        self.node = ""
        self.lock = threading.Lock()

    @property
    def url(self):
        return f"http://{self.bind}:{self.port}"

    def _ssh(self, command, timeout=40):
        r = subprocess.run(["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=15", self.ssh_host, command],
                           capture_output=True, text=True, timeout=timeout)
        if r.returncode != 0:
            raise RuntimeError(f"ssh failed with status {r.returncode}")
        lines = [x for x in r.stdout.splitlines() if x.strip()]
        return lines[-1].strip() if lines else ""

    def read_key(self):
        return self._ssh(f"cat {self.remote_dir}/api-key")

    def start(self):
        with self.lock:
            self.stop_locked()
            self.node = self._ssh(f"cat {self.remote_dir}/current-node")
            if not re.fullmatch(r"[A-Za-z0-9._-]+", self.node or ""):
                raise RuntimeError("no node name in current-node")
            self.proc = subprocess.Popen(
                ["ssh", "-N", "-o", "BatchMode=yes", "-o", "ExitOnForwardFailure=yes",
                 "-o", "ServerAliveInterval=30", "-o", "ServerAliveCountMax=3", "-o", "ConnectTimeout=15",
                 "-L", f"{self.bind}:{self.port}:{self.node}:{self.remote_port}", self.ssh_host],
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            time.sleep(3)
            if self.proc.poll() is not None:
                raise RuntimeError(f"tunnel ended with status {self.proc.returncode} (port in use?)")

    def stop_locked(self):
        if self.proc is not None and self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                self.proc.kill()
        self.proc = None

    def stop(self):
        with self.lock:
            self.stop_locked()

    def ensure(self, key, wait_until=None, log=print, pause=30):
        """Checks the server; restarts the tunnel and waits while it does not answer. Returns True when
        the server is healthy, False if wait_until (a time.time() value) passed first."""
        first = True
        while True:
            ok, why = health_check(self.url, key)
            if ok:
                return True
            if wait_until is not None and time.time() >= wait_until:
                return False
            log(f"server not reachable ({why}); {'starting' if first else 'restarting'} the tunnel")
            first = False
            try:
                self.start()
            except (RuntimeError, OSError, subprocess.TimeoutExpired) as e:
                log(f"tunnel: {e}")
            ok, why = health_check(self.url, key)
            if ok:
                return True
            time.sleep(pause)


# ---- network of the sandbox --------------------------------------------------------------------------------

INTERNAL_NETWORK = "ptstate-agent-int"
GATEWAY_IMAGE = "ptstate/py"


class Gateway:
    """The only way out of the internal network of the agent containers (in-container/proxy.py): an HTTP
    proxy that allows CONNECT to the listed hosts, and TCP relays to a self-hosted server."""

    def __init__(self, allow=(), relays=None, log_path=None, scrub=None, thinking_budget=None):
        self.eng = engine()
        self.scrub = scrub or (lambda text: text)
        self.name = f"ptstate-agent-gw-{os.getpid()}-{int(time.time())}"
        self.allow = sorted(set(allow))
        self.relays = dict(relays or {})  # port in the gateway -> "host:port"
        # Reasoning budget (tokens per response) that the relays set in the requests; None: unchanged.
        self.thinking_budget = int(thinking_budget) if thinking_budget else None
        self.log_path = log_path
        self.started = False

    def start(self):
        eng = self.eng
        remove_container(eng, self.name)
        r = subprocess.run([eng, "network", "inspect", INTERNAL_NETWORK], capture_output=True, text=True)
        if r.returncode != 0:
            r = subprocess.run([eng, "network", "create", "--internal", INTERNAL_NETWORK], capture_output=True,
                               text=True)
            if r.returncode != 0 and "exist" not in (r.stdout + r.stderr):
                raise RuntimeError("cannot create the internal network: " + (r.stderr or r.stdout).strip()[-200:])
        # Rootless Podman starts a container without a network of its own kind (slirp4netns or pasta), to
        # which no further network can be attached: the gateway starts on the default bridge network.
        outside = ["--network", "podman"] if eng == "podman" and os.getuid() != 0 else []
        cmd = [eng, "run", "-d", "--name", self.name, *outside, "-e", "PROXY_ALLOW=" + ",".join(self.allow),
               "-e", "PROXY_RELAY=" + ",".join(f"{p}={t}" for p, t in sorted(self.relays.items())),
               "-e", f"PROXY_THINKING_BUDGET={self.thinking_budget or 0}",
               "-v", f"{os.path.join(HERE, 'in-container')}:/harness:ro", GATEWAY_IMAGE,
               "python3", "/harness/proxy.py"]
        with engine_start():
            r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode != 0:
            raise RuntimeError("cannot start the gateway: " + (r.stderr or r.stdout).strip()[-200:])
        self.started = True
        r = subprocess.run([eng, "network", "connect", INTERNAL_NETWORK, self.name], capture_output=True, text=True)
        if r.returncode != 0:
            self.stop()
            raise RuntimeError("cannot attach the gateway: " + (r.stderr or r.stdout).strip()[-200:])
        for _ in range(30):
            if " START " in self.logs():
                return self
            time.sleep(0.5)
        self.stop()
        raise RuntimeError("the gateway did not start")

    def logs(self):
        r = subprocess.run([self.eng, "logs", self.name], capture_output=True, text=True)
        return r.stdout + r.stderr

    def alive(self):
        r = subprocess.run([self.eng, "inspect", self.name], capture_output=True, text=True)
        return r.returncode == 0 and re.search(r'"Running":\s*true', r.stdout) is not None

    def save_log(self):
        if self.log_path and self.started:
            text = self.scrub(self.logs())
            # The addresses of the relays belong to the machine, not to the experiment.
            for target in self.relays.values():
                for s in (target, target.rsplit(":", 1)[0]):
                    text = text.replace(s, "<model-server>")
            with open(self.log_path, "a") as f:
                f.write(text)

    def stop(self):
        if self.started:
            try:
                self.save_log()
            finally:
                remove_container(self.eng, self.name)
                self.started = False

    def proxy_url(self):
        return f"http://{self.name}:3128"

    def relay_url(self, port):
        return f"http://{self.name}:{port}"


def model_hosts(env):
    """Hosts that the CLI needs for the hosted model, from the environment that gives it access."""
    hosts = []
    resource = env.get("ANTHROPIC_FOUNDRY_RESOURCE")
    if resource:
        hosts.append(f"{resource}.services.ai.azure.com:443")
    for key in ("ANTHROPIC_BASE_URL", "ANTHROPIC_FOUNDRY_BASE_URL", "ANTHROPIC_BEDROCK_BASE_URL",
                "ANTHROPIC_VERTEX_BASE_URL"):
        m = re.match(r"https://([^/:]+)(?::(\d+))?", env.get(key, ""))
        if m:
            hosts.append(f"{m.group(1)}:{m.group(2) or 443}")
    if not hosts:
        hosts.append("api.anthropic.com:443")
    return [h.lower() for h in hosts]


def host_port(url):
    m = re.match(r"https?://([^/:]+)(?::(\d+))?", url)
    return f"{m.group(1)}:{m.group(2) or 80}"


# ---- transcript ------------------------------------------------------------------------------------------

TOKEN_KEYS = [("input_tokens", "inputTokens", "input"), ("output_tokens", "outputTokens", "output"),
              ("cache_creation_input_tokens", "cacheCreationInputTokens", "cache_creation"),
              ("cache_read_input_tokens", "cacheReadInputTokens", "cache_read")]
GUIDELINE_FILE = re.compile(r"(\.claude/skills/[^\s\"']*|SKILL\.md|evidence\.md|CLAUDE\.md|AGENTS\.md)")


# Progress events of the CLI while the model reasons (one per token with some servers).
THINKING_PROGRESS = '"subtype":"thinking_tokens"'
THINKING_DELTA = re.compile(r'"estimated_tokens_delta":(\d+)')


def parse_transcript(path):
    """Extracts the facts of a run from the stream-json transcript of the CLI."""
    res = {"result_event": False, "is_error": None, "result_subtype": "", "result_text": "", "num_turns": None,
           "duration_ms": None, "duration_api_ms": None, "cost_usd": None, "models": {}, "cli_version": "",
           "session_model": "", "skills_available": [], "skill_tool_uses": [], "guideline_files_read": [],
           "tool_uses": {}, "api_errors": []}
    per_message = {}  # message id -> (model, usage); the last event of a message has its final usage
    tokens = {k: 0 for _, _, k in TOKEN_KEYS}
    try:
        f = open(path, errors="replace")
    except OSError:
        return res, tokens, "none"
    with f:
        for line in f:
            line = line.strip()
            if not line.startswith("{"):
                continue
            try:
                ev = json.loads(line)
            except json.JSONDecodeError:
                continue
            t = ev.get("type")
            if t == "system" and ev.get("subtype") == "init":
                res["cli_version"] = ev.get("claude_code_version", "") or res["cli_version"]
                res["session_model"] = ev.get("model", "")
                res["skills_available"] = ev.get("skills", []) or []
            elif t == "system" and ev.get("subtype") == "api_retry":
                res["api_errors"].append(str(ev.get("error", ""))[:200])
            elif t == "assistant":
                msg = ev.get("message", {}) or {}
                if ev.get("error"):
                    res["api_errors"].append(str(ev.get("error"))[:200])
                if msg.get("id") and msg.get("usage"):
                    per_message[msg["id"]] = (msg.get("model", ""), msg["usage"])
                for block in msg.get("content", []) or []:
                    if not isinstance(block, dict) or block.get("type") != "tool_use":
                        continue
                    name = block.get("name", "")
                    res["tool_uses"][name] = res["tool_uses"].get(name, 0) + 1
                    inp = block.get("input", {}) or {}
                    if name == "Skill":
                        res["skill_tool_uses"].append(str(inp.get("skill") or inp.get("command") or inp))
                    else:
                        text = " ".join(str(inp.get(k, "")) for k in ("file_path", "path", "command", "pattern"))
                        for m in GUIDELINE_FILE.findall(text):
                            if m not in res["guideline_files_read"]:
                                res["guideline_files_read"].append(m)
            elif t == "result":
                res["result_event"] = True
                res["is_error"] = bool(ev.get("is_error"))
                res["result_subtype"] = ev.get("subtype", "")
                res["result_text"] = str(ev.get("result", ""))[:2000]
                res["num_turns"] = ev.get("num_turns")
                res["duration_ms"] = ev.get("duration_ms")
                res["duration_api_ms"] = ev.get("duration_api_ms")
                res["cost_usd"] = ev.get("total_cost_usd")
                for model, u in (ev.get("modelUsage", {}) or {}).items():
                    res["models"][model] = {k: int(u.get(camel, 0) or 0) for _, camel, k in TOKEN_KEYS}
                    res["models"][model]["cost_usd"] = u.get("costUSD")
    if res["models"]:
        source = "result event (modelUsage)"
        for u in res["models"].values():
            for _, _, k in TOKEN_KEYS:
                tokens[k] += u[k]
    else:
        # No result event (time limit, crash): sum over the messages of the transcript, which misses the
        # requests that the CLI makes outside the conversation.
        source = "messages of the transcript" if per_message else "none"
        for model, u in per_message.values():
            m = res["models"].setdefault(model, {k: 0 for _, _, k in TOKEN_KEYS})
            for snake, _, k in TOKEN_KEYS:
                m[k] += int(u.get(snake, 0) or 0)
                tokens[k] += int(u.get(snake, 0) or 0)
    return res, tokens, source


def is_infra_error(*texts):
    return any(t and _infra_re.search(t) for t in texts)


# ---- one run ---------------------------------------------------------------------------------------------

def run_agent(run_dir, *, task, condition, config, tasks_root=DEFAULT_TASKS, guidelines=DEFAULT_GUIDELINES,
              timeout=1800, effort=None, api_settings="~/.claude/settings.foundry.json", qwen_url=None,
              qwen_key=None, extra_env=None, labels=None, image=None, gateway=None, hard_margin=240, log=print):
    """Runs the agent once and writes run.json, transcript.jsonl, stderr.txt, diff.patch, and workspace/
    into run_dir (which must not exist). Returns the content of run.json.

    With a gateway (class Gateway, started by the caller with the hosts of model_hosts() and a relay to
    the self-hosted server), the container is attached only to the internal network and reaches nothing
    but the model; without one it uses the default network of the engine."""
    eng = engine()
    os.makedirs(run_dir)
    out_dir = os.path.join(run_dir, "out")
    os.makedirs(out_dir)
    info = prepare_input(run_dir, tasks_root, task, condition, guidelines)
    image = image or task_image(tasks_root, task)

    if config == "sonnet":
        env, secrets, recorded = sonnet_env(api_settings)
        effort = effort or None
    elif config == "qwen":
        if not qwen_url or not qwen_key:
            raise SystemExit("error: the configuration qwen needs the address and the key of the server")
        env, secrets, recorded = qwen_env(qwen_url, qwen_key)
        effort = effort or "medium"
    else:
        raise SystemExit(f"error: unknown configuration {config}")
    network = []
    if gateway is not None:
        network = ["--network", INTERNAL_NETWORK]
        if config == "qwen":
            port = next((p for p, t in gateway.relays.items() if t == host_port(qwen_url)), None)
            if port is None:
                raise SystemExit("error: the gateway has no relay to the self-hosted server")
            env["ANTHROPIC_BASE_URL"] = gateway.relay_url(port)
            env["NO_PROXY"] = env["no_proxy"] = gateway.name
        else:
            env["HTTPS_PROXY"] = env["https_proxy"] = gateway.proxy_url()
    extra_env = dict(extra_env or {})
    env.update(extra_env)
    env.update({"AGENT_MODEL": recorded["model"], "AGENT_TIMEOUT": str(int(timeout)),
                "AGENT_EFFORT": effort or "", "DISABLE_AUTOUPDATER": "1",
                "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1"})
    scrub = Scrubber(secrets)

    record = {"run_id": os.path.basename(os.path.normpath(run_dir)), "task": task, "condition": condition,
              "config": config, **(labels or {}), "model": recorded["model"], "small_model": recorded["small_model"],
              "access": recorded["access"], "effort": effort or "(default of the CLI)", "extra_env": extra_env,
              "thinking_budget": gateway.thinking_budget if gateway is not None and config == "qwen" else None,
              "time_limit_s": int(timeout), "network": "restricted to the model" if gateway is not None else "open",
              "image": image, "image_id": image_id(eng, image), "engine": eng,
              "guidelines_commit": info.get("guidelines_commit", ""), "condition_files": info["condition_files"],
              "study_commit": git_commit_of(ROOT), "start": now_iso()}

    name = "ptstate-agent-" + re.sub(r"[^A-Za-z0-9_.-]", "-", record["run_id"]) + f"-{os.getpid()}-{int(time.time())}"
    tmp = tempfile.mkdtemp(prefix="ptstate-agent-")
    env_file = os.path.join(tmp, "env")
    fd = os.open(env_file, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w") as f:
        for k, v in env.items():
            f.write(f"{k}={v}\n")
    cmd = [eng, "run", "--name", name, *network, *run_as_user(eng), "--env-file", env_file,
           "-v", f"{os.path.join(run_dir, 'input')}:/in:ro", "-v", f"{out_dir}:/out",
           "-v", f"{os.path.join(HERE, 'in-container')}:/harness:ro", image, "sh", "/harness/agent-run.sh"]
    transcript = os.path.join(run_dir, "transcript.jsonl")
    thinking = [0]
    t0 = time.time()
    hard_timeout = False
    try:
        with open(transcript, "w") as tf, open(os.path.join(run_dir, "engine-stderr.txt"), "w") as ef:
            with engine_start():
                proc = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                        stderr=subprocess.PIPE, text=True, errors="replace")

            def pump(src, dst, progress=None):
                for line in src:
                    if progress is not None and THINKING_PROGRESS in line:
                        # One event per token of reasoning: counted, not stored.
                        m = THINKING_DELTA.search(line)
                        progress[0] += int(m.group(1)) if m else 0
                        continue
                    dst.write(scrub(line))
                    dst.flush()

            threads = [threading.Thread(target=pump, args=(proc.stdout, tf, thinking), daemon=True),
                       threading.Thread(target=pump, args=(proc.stderr, ef), daemon=True)]
            for th in threads:
                th.start()
            # The time limit is enforced inside the container; the limit here only catches a stuck container.
            # It is measured with the wall clock in short waits: the monotonic clock of a host can run at
            # another rate than the clock of the containers (8 % faster under WSL 2 on the pilot machine,
            # which ended the sessions before the limit inside the container was reached).
            while proc.poll() is None and time.time() - t0 < timeout + hard_margin:
                try:
                    proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    pass
            if proc.poll() is None:
                hard_timeout = True
                subprocess.run([eng, "kill", name], capture_output=True, text=True)
                try:
                    proc.wait(timeout=60)
                except subprocess.TimeoutExpired:
                    proc.kill()
            for th in threads:
                th.join(timeout=30)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    wall = time.time() - t0

    final_ws = os.path.join(run_dir, "workspace")
    if os.path.isdir(os.path.join(out_dir, "workspace")):
        os.rename(os.path.join(out_dir, "workspace"), final_ws)
    else:
        # The script in the container did not get to copy the workspace out: take it from the container.
        os.makedirs(final_ws)
        r = subprocess.run([eng, "cp", f"{name}:/work/.", final_ws + os.sep], capture_output=True, text=True)
        shutil.rmtree(os.path.join(final_ws, ".git"), ignore_errors=True)
        if r.returncode != 0 or not os.listdir(final_ws):
            shutil.rmtree(final_ws, ignore_errors=True)
    remove_container(eng, name)

    def take(fname, default=""):
        p = os.path.join(out_dir, fname)
        try:
            with open(p, errors="replace") as f:
                return f.read()
        except OSError:
            return default

    stderr_text = scrub(take("stderr.txt"))
    with open(os.path.join(run_dir, "stderr.txt"), "w") as f:
        f.write(stderr_text)
    exit_status = take("exit-status").strip()
    cli_version = take("cli-version.txt").strip()
    for fname in ("git-status.txt", "git-log.txt"):
        if os.path.exists(os.path.join(out_dir, fname)):
            os.replace(os.path.join(out_dir, fname), os.path.join(run_dir, fname))
    ended_flag = take("ended-after-result").strip() == "1"
    shutil.rmtree(out_dir, ignore_errors=True)

    facts, tokens, source = parse_transcript(transcript)
    engine_err = ""
    try:
        with open(os.path.join(run_dir, "engine-stderr.txt"), errors="replace") as f:
            engine_err = f.read()
    except OSError:
        pass

    ended_after_result = ended_flag
    timed_out = (hard_timeout or exit_status in ("124", "137")) and not ended_after_result
    if timed_out:
        status = "timeout"
    elif exit_status == "":
        status = "infra_error"  # the container did not run the agent at all
    elif facts["result_event"] and not facts["is_error"] and not facts["result_text"].startswith("API Error"):
        status = "completed"
    elif is_infra_error(facts["result_text"], stderr_text[-4000:], *facts["api_errors"][-3:]):
        status = "infra_error"
    else:
        status = "agent_error"

    diff = {"added": [], "changed": [], "deleted": []}
    if os.path.isdir(final_ws):
        diff = make_diff(os.path.join(run_dir, "input", "workspace"), final_ws, os.path.join(run_dir, "diff.patch"))

    skills = sorted(set(facts["skill_tool_uses"]))
    record.update({
        "end": now_iso(), "wall_s": round(wall, 1), "status": status, "exit_status": exit_status,
        "hard_timeout": hard_timeout, "ended_after_result": ended_after_result, "cli_version": cli_version or facts["cli_version"],
        "session_model": facts["session_model"], "result_event": facts["result_event"],
        "result_subtype": facts["result_subtype"],
        "result_text": scrub(facts["result_text"])[:1000], "num_turns": facts["num_turns"],
        "duration_ms": facts["duration_ms"], "duration_api_ms": facts["duration_api_ms"],
        "tokens": {**tokens, "total": sum(tokens.values())}, "tokens_source": source,
        "thinking_tokens_estimated": thinking[0],
        "tokens_by_model": facts["models"], "cost_usd": facts["cost_usd"],
        "skills_available": facts["skills_available"], "skills_loaded": skills,
        "guideline_files_read": facts["guideline_files_read"],
        "guidelines_used": bool(skills or [g for g in facts["guideline_files_read"] if "skills" in g or "SKILL" in g
                                            or "evidence" in g]),
        "tool_uses": facts["tool_uses"], "api_errors": [scrub(e) for e in facts["api_errors"][-5:]],
        "files_added": diff["added"], "files_changed": diff["changed"], "files_deleted": diff["deleted"],
        "engine_stderr_tail": scrub(engine_err[-500:]),
    })
    with open(os.path.join(run_dir, "run.json"), "w") as f:
        json.dump(record, f, indent=1)
        f.write("\n")
    return record


def grade_run(run_dir, task, grader=DEFAULT_GRADER, timeout=7200):
    """Grades the final workspace of a run with the grader of the task; returns the content of
    grade/result.json, or None if the grading did not complete."""
    ws = os.path.join(run_dir, "workspace")
    out = os.path.join(run_dir, "grade")
    if not os.path.isdir(ws) or not os.path.exists(grader):
        return None
    shutil.rmtree(out, ignore_errors=True)
    os.makedirs(out)
    with open(os.path.join(run_dir, "grade.log"), "w") as log:
        try:
            r = subprocess.run([grader, task, ws, out], stdout=log, stderr=subprocess.STDOUT, timeout=timeout)
        except (OSError, subprocess.TimeoutExpired) as e:
            log.write(f"\ngrader: {e}\n")
            return None
    if r.returncode != 0:
        return None
    try:
        with open(os.path.join(out, "result.json")) as f:
            return json.load(f)
    except (OSError, json.JSONDecodeError):
        return None
