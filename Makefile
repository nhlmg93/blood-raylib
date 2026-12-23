RAYLIB := 19358c40d7bd5bccc1e89676cd445aa78e94795b
UP := .deps/raylib
SRC := $(UP)/src
LIBS := $(SRC)/libraylib.a -lGL -lX11 -lm -lpthread -ldl
.PHONY: all deps generate signatures test verify frames package
all: package

deps:
	@blood --version | grep -F 'blood 0.0.19 '
	@test "$$(uname -sm)" = 'Linux x86_64'
	@if ! test -d $(UP)/.git; then \
	    git init -q $(UP) && git -C $(UP) fetch -q --depth=1 https://github.com/raysan5/raylib $(RAYLIB) && \
	    git -C $(UP) checkout -q --detach FETCH_HEAD; fi
	@test "$$(git -C $(UP) rev-parse HEAD)" = '$(RAYLIB)' || { echo 'Wrong Raylib revision in $(UP)'; exit 1; }
	git -C $(UP) diff --exit-code HEAD -- src tools/rlparser/output/raylib_api.json
	$(MAKE) -C $(SRC) PLATFORM=PLATFORM_DESKTOP

generate: deps
	python3 tools/generate.py
	python3 tools/check_package.py
	python3 tools/abi.py
	python3 tools/raymath.py
	python3 tools/mathcheck.py

signatures: generate
	clang -std=c11 -Werror -Itools -I$(SRC) .deps/signatures.c $(LIBS) -o .deps/signatures
	.deps/signatures
	python3 tools/calls.py

# The root is the library. Build an independent workspace member against it.
package:
	blood pkg fetch
	blood run app.main
	sh tools/check_dependency.sh

test: generate
	blood pkg fetch
	blood test
	blood test --release
	blood test --release --seeds 256
	blood check
	blood lint
	blood build showcase.main -o showcase

frames: test
	python3 tools/frames.py ./showcase

verify: signatures package frames

# The gallery programs in examples/ are maintained as source.
# Use an isolated virtual display for replay.
.PHONY: gallery-build gallery-verify
GALLERY_JOBS ?= 6
gallery-build: deps
	python3 tools/gallery/run.py build -j $(GALLERY_JOBS)

gallery-verify: deps
	python3 tools/gallery/run.py verify -j $(GALLERY_JOBS)
