include ../config.mk

CXXFLAGS += -I../include
LDFLAGS := -L../src -lSU3 $(LDFLAGS)

.PHONY: all
all: smoke

smoke: smoke.cpp ../src/libSU3.a
	$(CXX) $(CXXFLAGS) -o $@ $< $(LDFLAGS)

.PHONY: test
test: smoke
	./smoke

.PHONY: clean
clean:
	rm -rf smoke
