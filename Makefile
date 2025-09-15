# Makefile for QGIS Railway Curve Plugin

# Plugin name
PLUGINNAME = railway_curve

# Files to include in the plugin
PLUGIN_FILES = \
	__init__.py \
	$(PLUGINNAME).py \
	$(PLUGINNAME)_dialog.py \
	$(PLUGINNAME)_dialog_base.ui \
	metadata.txt \
	icon.png \
	resources.py \
	resources.qrc

# Extra files to include (documentation, etc.)
EXTRA_FILES = \
	README.md

# Compiled files
COMPILED_RESOURCE_FILES = resources.py

# Default target
default: compile

# Compile resources
compile: $(COMPILED_RESOURCE_FILES)

# Resource compilation rule
resources.py: resources.qrc icon.png
	@echo "Compiling resources..."
	pyrcc5 -o $@ $<

# Clean compiled files
clean:
	@echo "Cleaning compiled files..."
	rm -f $(COMPILED_RESOURCE_FILES)
	rm -f *.pyc
	rm -rf __pycache__
	rm -f *.zip

# Create plugin zip file for release
zip: compile
	@echo "Creating plugin zip file..."
	@# Get version from metadata.txt
	$(eval VERSION := $(shell grep "^version=" metadata.txt | cut -d'=' -f2))
	$(eval ZIPNAME := $(PLUGINNAME)-$(VERSION).zip)
	@echo "Building $(ZIPNAME)..."
	@# Create temporary directory
	@rm -rf $(PLUGINNAME)
	@mkdir -p $(PLUGINNAME)
	@# Copy plugin files
	@for file in $(PLUGIN_FILES); do \
		if [ -f $$file ]; then \
			cp $$file $(PLUGINNAME)/; \
		fi; \
	done
	@# Copy extra files if they exist
	@for file in $(EXTRA_FILES); do \
		if [ -f $$file ]; then \
			cp $$file $(PLUGINNAME)/; \
		fi; \
	done
	@# Create zip file
	@zip -r $(ZIPNAME) $(PLUGINNAME)
	@# Remove temporary directory
	@rm -rf $(PLUGINNAME)
	@echo "Created $(ZIPNAME)"

# Deploy plugin to QGIS plugin directory (for testing)
deploy: compile
	@echo "Deploying plugin to QGIS..."
	@# Find QGIS plugin directory
	$(eval QGIS_PLUGIN_DIR := $(HOME)/.local/share/QGIS/QGIS3/profiles/default/python/plugins)
	@mkdir -p "$(QGIS_PLUGIN_DIR)/$(PLUGINNAME)"
	@# Copy all plugin files
	@for file in $(PLUGIN_FILES); do \
		if [ -f $$file ]; then \
			cp $$file "$(QGIS_PLUGIN_DIR)/$(PLUGINNAME)/"; \
		fi; \
	done
	@echo "Plugin deployed to $(QGIS_PLUGIN_DIR)/$(PLUGINNAME)"
	@echo "Restart QGIS to load the updated plugin"

# Check code quality
check:
	@echo "Checking Python code quality..."
	@# Check if flake8 is installed
	@which flake8 > /dev/null 2>&1 || (echo "flake8 not found. Install with: pip install flake8" && exit 1)
	flake8 $(PLUGINNAME).py $(PLUGINNAME)_dialog.py --max-line-length=120 --ignore=E402,W503

# Show help
help:
	@echo "Makefile for QGIS Railway Curve Plugin"
	@echo ""
	@echo "Available targets:"
	@echo "  compile  - Compile resource files (default)"
	@echo "  clean    - Remove compiled files"
	@echo "  zip      - Create plugin zip file for release"
	@echo "  deploy   - Deploy plugin to QGIS for testing"
	@echo "  check    - Check code quality with flake8"
	@echo "  help     - Show this help message"
	@echo ""
	@echo "Usage:"
	@echo "  make           - Compile resources"
	@echo "  make zip       - Create release zip file"
	@echo "  make deploy    - Install to QGIS for testing"

.PHONY: default compile clean zip deploy check help