# Bugs / Known Issues

## Color and brightness are wireless-only
- Commands `color` and `brightness` currently require the wireless dongle and will fail with "Wireless AULA dongle not found." when using a wired connection.
- This matches the current implementation (they use wireless-specific parameter sequences), but may not reflect actual hardware capability.
- To fix: investigate if these adjustments work over the wired path; if yes, extend support in `aula_f75/core.py` and CLI.
