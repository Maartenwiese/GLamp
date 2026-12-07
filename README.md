# Google dLight — Home Assistant Integration

Local-network Home Assistant integration for the **Google dLight** (`GLAMP001`) smart desk lamp.

## Features
- **Simple setup:** Only requires the lamp's **IP Address**. Device ID, model, hardware version, and firmware version are discovered automatically.
- **100% local:** Communicates directly with the lamp over your local network (UDP port `9478`/`9487` for discovery, TCP port `3333` for control and state). No cloud account or external dependencies required.
- **Full API support:**
  - Power (`on` / `off`)
  - Brightness (`0`–`100%`, 1% steps)
  - Color temperature (`2600K`–`6000K`, 100K steps)
  - Live state polling (`QUERY_DEVICE_STATES`) & device metadata (`QUERY_DEVICE_INFO`)

## Installation

### Option 1: HACS (Custom Repository)
1. Open **HACS** in Home Assistant.
2. Click the three-dot menu (top right) → **Custom repositories**.
3. Add this repository URL with category **Integration**.
4. Search for **Google dLight** and click **Download**.
5. Restart Home Assistant.

### Option 2: Manual Installation
1. Copy `custom_components/dlight` into your Home Assistant `config/custom_components/dlight` directory.
2. Restart Home Assistant.

## Configuration
1. Go to **Settings → Devices & Services → Add Integration**.
2. Search for **Google dLight**.
3. Enter the lamp's **IP Address** (e.g., `192.168.1.23`) and submit.
