# Build the project's own PC-98 font image (spec/font/font.md).
# (c) @saitamanistan
#
#   make            fetch the recorded archives (once each)
#                   and build build/font/{pc98font.bin,font.rom}
#   make audit      run the section 7 self-audit on the image
#   make clean      remove the built image (the vendor archive
#                   is kept; remove font/vendor by hand to force
#                   a re-fetch)
#
# The archives are NOT stored in this repository; they are
# fetched from their public sources and verified against the
# SHA-256 hashes recorded in NOTICE.md.  The BDFs extracted
# from them are the build's only glyph inputs.

PYTHON ?= python3

ARCHIVE = shinonome-0.9.11p1.tar.bz2
ARCHIVE_URL = http://openlab.jp/efont/dist/shinonome/$(ARCHIVE)
ARCHIVE_SHA256 = 95663c95c92ba5765f63ccbdf033eb93b707be01812a989c548db943479c838f
FONT8X8 = font8x8_basic.h
FONT8X8_URL = https://raw.githubusercontent.com/dhepper/font8x8/master/$(FONT8X8)
FONT8X8_SHA256 = 49d8df366296b203ca3211bc0672cf2a762135bf12710735b6292756b19dffd5
UNIFONT = unifont_jp-18.0.02.bdf.gz
UNIFONT_URL = https://ftpmirror.gnu.org/unifont/unifont-18.0.02/$(UNIFONT)
UNIFONT_FALLBACK_URL = https://ftp.gnu.org/gnu/unifont/unifont-18.0.02/$(UNIFONT)
UNIFONT_SHA256 = 5d591bdd0373d95762142bdf29e26935bce750d1ea2db626607f402c1bf2437a
VENDOR = vendor
BDF_DIR = $(VENDOR)/shinonome-0.9.11/bdf
UNIFONT_BDF = $(VENDOR)/unifont-18.0.02/unifont_jp.bdf
OUT_DIR = ../../dist/font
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

$(VENDOR)/$(UNIFONT):
	mkdir -p $(VENDOR)
	curl -fL --connect-timeout 15 --retry 2 -o $@ $(UNIFONT_URL) || curl -fL --connect-timeout 20 --retry 2 -o $@ $(UNIFONT_FALLBACK_URL)
	echo "$(UNIFONT_SHA256)  $@" | sha256sum -c -

$(UNIFONT_BDF): $(VENDOR)/$(UNIFONT)
	mkdir -p $(VENDOR)/unifont-18.0.02
	gunzip -c $(VENDOR)/$(UNIFONT) > $@
	touch $@

$(IMAGE): build_font.py $(BDF_DIR)/shnmk16.bdf $(VENDOR)/$(FONT8X8) $(UNIFONT_BDF)
	$(PYTHON) build_font.py --bdf-dir $(BDF_DIR) --font8x8 $(VENDOR)/$(FONT8X8) --unifont-bdf $(UNIFONT_BDF) --out-dir $(OUT_DIR)

audit: $(IMAGE)
	$(PYTHON) audit_font.py $(IMAGE) --bdf-dir $(BDF_DIR)

clean:
	rm -rf $(OUT_DIR)

.PHONY: all audit clean
