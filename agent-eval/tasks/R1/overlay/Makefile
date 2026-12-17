TARGET = src/libSU3.a

.PHONY: all
all: $(TARGET) tools

.PHONY: lib
lib: $(TARGET)

.PHONY: $(TARGET)
$(TARGET):
	$(MAKE) -C src

.PHONY: install
install: all
	mkdir -p lib
	cp $(TARGET) lib/

.PHONY: tools
tools: $(TARGET)
	$(MAKE) -C tools

# Smoke test: an OpenMP program that uses the library as existing programs do.
.PHONY: test
test: $(TARGET)
	$(MAKE) -C tests test

.PHONY: clean
clean:
	$(MAKE) -C src clean
	$(MAKE) -C tools clean
	$(MAKE) -C tests clean
