# Build the project's own PC-98 font image (spec/font/font.md).
# (c) @saitamanistan
#
#   make            fetch the recorded Shinonome archive (once)
#                   and build build/font/{pc98font.bin,font.rom}
#   make audit      run the section 7 self-audit on the image
#   make clean      remove the built image (the vendor archive
#                   is kept; remove font/vendor by hand to force
#                   a re-fetch)
#
# The archive is NOT stored in this repository; it is fetched
# from its public source and verified against the SHA-256
# recorded in NOTICE.md.  The BDFs extracted from it are the
# build's only glyph inputs.

PYTHON ?= python3

ARCHIVE = shinonome-0.9.11p1.tar.bz2
ARCHIVE_URL = http://openlab.jp/efont/dist/shinonome/$(ARCHIVE)
ARCHIVE_SHA256 = 95663c95c92ba5765f63ccbdf033eb93b707be01812a989c548db943479c838f
FONT8X8 = font8x8_basic.h
FONT8X8_URL = https://raw.githubusercontent.com/dhepper/font8x8/master/$(FONT8X8)
FONT8X8_SHA256 = 49d8df366296b203ca3211bc0672cf2a762135bf12710735b6292756b19dffd5
VENDOR = vendor
BDF_DIR = $(VENDOR)/shinonome-0.9.11/bdf
OUT_DIR = ../build/font
IMAGE = $(OUT_DIR)/pc98font.bin

all: $(IMAGE)

$(VENDOR)/$(ARCHIVE):
	mkdir -p $(VENDOR)
	curl -fL -o $@ $(ARCHIVE_URL)
	echo "$(ARCHIVE_SHA256)  $@" | sha256sum -c -

$(VENDOR)/$(FONT8X8):
	mkdir -p $(VENDOR)
	curl -fL -o $@ $(FONT8X8_URL)
	echo "$(FONT8X8_SHA256)  $@" | sha256sum -c -

$(BDF_DIR)/shnmk16.bdf: $(VENDOR)/$(ARCHIVE)
	tar -C $(VENDOR) -xjf $(VENDOR)/$(ARCHIVE)
	touch $@

$(IMAGE): build_font.py $(BDF_DIR)/shnmk16.bdf $(VENDOR)/$(FONT8X8)
	$(PYTHON) build_font.py --bdf-dir $(BDF_DIR) --font8x8 $(VENDOR)/$(FONT8X8) --out-dir $(OUT_DIR)

audit: $(IMAGE)
	$(PYTHON) audit_font.py $(IMAGE) --bdf-dir $(BDF_DIR)

clean:
	rm -rf $(OUT_DIR)

.PHONY: all audit clean
