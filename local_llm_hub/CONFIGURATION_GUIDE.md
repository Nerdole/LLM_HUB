# LLM Hub - Configuration Agent System

## Overview

LLM Hub now includes a **no-code, low-code configuration agent** that allows you to manage LLM providers, models, and system settings through:

1. **Web Dashboard** - Intuitive UI for managing configurations visually
2. **Natural Language Commands** - Parse and execute configuration commands in plain English
3. **REST API** - Programmatic configuration management
4. **JSON/YAML Files** - Configuration-as-code approach with file-based persistence

---

## Quick Start

### 1. Start the Application

```bash
cd local_llm_hub
python main.py
```

The application will:
- Load `config.json` automatically
- Initialize all enabled providers from configuration
- Start FastAPI server on `http://0.0.0.0:8080`

### 2. Access the Dashboard

Open your browser and navigate to: **http://localhost:8080**

You'll see three tabs:
- 📊 **Dashboard** - Real-time provider status and models
- ⚙️ **Configuration** - Manage providers and system settings
- 💬 **Commands** - Execute natural language commands

---

## Configuration System Architecture

```
┌─────────────────────────────────────────────────────┐
│  Web UI Dashboard  │  REST API  │  Cmd Parser  │    │
└──────────────────────────────────────────────────────┘
                      ↓
            ┌─────────────────────┐
            │  Command Executor   │
            │ (config_executor)   │
            └─────────────────────┘
                      ↓
        ┌──────────────────────────────┐
        │  ConfigManager               │
        │  (File I/O + Persistence)    │
        └──────────────────────────────┘
                      ↓
                ┌────────────┐
                │ config.json│
                └────────────┘
                      ↓
        ┌──────────────────────────────┐
        │  ModelManager                │
        │  (Provider Initialization)   │
        └──────────────────────────────┘
                      ↓
          ┌──────────────────────┐
          │  Providers           │
          │  (OllamaProvider...) │
          └──────────────────────┘
```

---

## Core Components

### 1. **Configuration Models** (`config/models.py`)
Pydantic-based configuration schema defining:
- `AppConfig` - Root configuration
- `ProviderConfig` - Provider settings (endpoint, port, timeouts, etc.)
- `ModelConfig` - Per-model settings (temperature, max_tokens, etc.)
- `SystemConfig` - System-wide settings (refresh intervals, logging, etc.)
- `AgentBehaviorConfig` - Agent rules (fallback, auto-select, etc.)

### 2. **Config Manager** (`config/config_manager.py`)
Handles:
- Loading/saving configuration from `config.json`
- Validation using Pydantic
- Backup creation before writes
- Environment variable substitution (${VAR_NAME} syntax)
- JSON/YAML export

### 3. **Command Parser** (`agents/command_parser.py`)
Parses natural language commands into structured intents:
- **Intent Types**: add_provider, remove_provider, list_providers, test_provider, set_model_param, set_system_param, describe_config, help
- **Pattern Matching**: Regex-based intent detection with entity extraction
- **Examples**: "add ollama on port 11435", "set temperature to 0.8 for llama2"

### 4. **Command Executor** (`agents/command_executor.py`)
Executes parsed commands:
- Add/remove/update providers
- Modify model and system settings
- Test provider connectivity
- Query configuration

### 5. **Configuration API** (`api/config_routes.py`)
REST endpoints for:
- `/api/config` - GET/POST configuration
- `/api/config/validate` - Validate configuration
- `/api/config/schema` - Get JSON schema for form generation
- `/api/command` - Execute natural language commands
- `/api/providers/*` - Manage providers (list, add, delete, test)
- `/api/info` - System information

---

## Configuration File Format

### Basic Structure

```json
{
  "version": "1.0.0",
  "app_name": "LLM Hub",
  "debug": false,
  "providers": [],
  "system": {},
  "agent_behavior": {}
}
```

### Adding a Provider

**Via Web UI:**
1. Go to **⚙️ Configuration** tab
2. Click **Providers Management** → **Add New Provider**
3. Fill in the form:
   - **Provider Name**: ollama-local
   - **Provider Type**: ollama
   - **Endpoint**: localhost (or IP address)
   - **Port**: 11434
4. Click **✅ Add Provider**

**Via Command (Natural Language):**
```
"add ollama provider on port 11435"
```

**Via JSON (Manual Edit):**
```json
{
  "name": "ollama-local",
  "type": "ollama",
  "enabled": true,
  "endpoint": "http://localhost",
  "port": 11434,
  "timeout": 30,
  "max_retries": 3,
  "retry_delay": 1.0,
  "verify_ssl": true,
  "models": [],
  "custom_config": {}
}
```

### Provider Configuration Options

| Option | Type | Default | Description |
|--------|------|---------|-------------|
| `name` | string | - | Unique identifier for provider |
| `type` | string | - | Provider type (ollama, etc.) |
| `enabled` | bool | true | Whether provider is active |
| `endpoint` | string | - | Provider URL/hostname |
| `port` | int | - | Provider port number |
| `api_key` | string | null | API key if required |
| `timeout` | int | 30 | Request timeout in seconds |
| `max_retries` | int | 3 | Max retry attempts |
| `retry_delay` | float | 1.0 | Delay between retries |
| `verify_ssl` | bool | true | Verify SSL certificates |
| `models` | array | [] | Model-specific configurations |
| `custom_config` | object | {} | Provider-specific settings |

### Model Configuration

```json
{
  "name": "llama2",
  "temperature": 0.7,
  "max_tokens": 2048,
  "top_p": 0.9,
  "top_k": 40,
  "repeat_penalty": 1.1,
  "custom_params": {}
}
```

### System Configuration

```json
{
  "refresh_interval": 5,
  "max_concurrent_requests": 5,
  "request_timeout": 60,
  "log_level": "INFO",
  "enable_debug": false,
  "cors_origins": ["*"],
  "cache_enabled": true,
  "cache_ttl": 300
}
```

### Agent Behavior Configuration

```json
{
  "auto_select_enabled": false,
  "auto_select_strategy": "round-robin",
  "provider_priority": ["ollama-local"],
  "fallback_rules": [],
  "default_model": "llama2",
  "model_selection_strategy": "first-available",
  "enable_model_caching": true,
  "cache_expiry_minutes": 10
}
```

---

## Natural Language Commands

### Command Examples

**Provider Management:**
```
"add ollama provider on port 11435"
"remove ollama-local"
"test ollama-local"
"list providers"
"update ollama-local endpoint to 192.168.1.100"
```

**Model Settings:**
```
"set temperature to 0.8 for llama2"
"set max_tokens to 4096 for mistral"
```

**System Settings:**
```
"set refresh_interval to 10"
"set cache to true"
"enable debug mode"
```

**Configuration Queries:**
```
"show configuration"
"help"
```

### Using Commands in Dashboard

1. Go to **💬 Commands** tab
2. Enter natural language command in the input field
3. Click **⚡ Execute**
4. View response (success/failure + details)
5. Use **Example Commands** panel for quick reference

### Using Commands via API

```bash
curl -X POST http://localhost:8080/api/command \
  -H "Content-Type: application/json" \
  -d '{"command": "list providers"}'
```

---

## REST API Reference

### Get Current Configuration

```bash
GET /api/config
```

Response:
```json
{
  "version": "1.0.0",
  "app_name": "LLM Hub",
  "providers": [...],
  "system": {...},
  "agent_behavior": {...}
}
```

### Save Configuration

```bash
POST /api/config/save
Content-Type: application/json

{...configuration object...}
```

### List Providers

```bash
GET /api/providers
```

Response:
```json
{
  "providers": [
    {
      "name": "ollama-local",
      "type": "ollama",
      "endpoint": "http://localhost",
      "port": 11434,
      "enabled": true,
      "timeout": 30
    }
  ],
  "count": 1
}
```

### Add Provider

```bash
POST /api/providers/add
Content-Type: application/json

{
  "name": "ollama-new",
  "type": "ollama",
  "enabled": true,
  "endpoint": "localhost",
  "port": 11435,
  "timeout": 30,
  "max_retries": 3,
  "retry_delay": 1.0,
  "verify_ssl": true,
  "models": [],
  "custom_config": {}
}
```

### Test Provider Connectivity

```bash
POST /api/providers/test
Content-Type: application/json

{"provider_name": "ollama-local"}
```

Response:
```json
{
  "success": true,
  "provider_name": "ollama-local",
  "status": "Online",
  "models_count": 3,
  "models": ["llama2", "mistral", "neural-chat"],
  "message": "Provider is online with 3 model(s)"
}
```

### Execute Command

```bash
POST /api/command
Content-Type: application/json

{"command": "list providers"}
```

Response:
```json
{
  "success": true,
  "message": "Configured Providers:\n• ollama-local (ollama) - http://localhost:11434",
  "intent": "list_providers",
  "entities": {}
}
```

### Get Configuration Schema

```bash
GET /api/config/schema
```

Returns JSON Schema for configuration (useful for form generation).

### Get System Info

```bash
GET /api/info
```

Response:
```json
{
  "app_name": "LLM Hub",
  "app_version": "1.0.0",
  "debug": false,
  "providers_total": 1,
  "providers_online": 1,
  "models_available": 5
}
```

---

## Advanced Features

### 1. **Environment Variable Substitution**

Use `${VAR_NAME}` syntax in configuration:

```json
{
  "endpoint": "http://localhost",
  "port": "${OLLAMA_PORT}",
  "api_key": "${API_KEY}"
}
```

When loaded, environment variables are automatically substituted.

### 2. **Configuration Backups**

Automatic backups are created before saving:
- Location: `.config_backups/` directory
- Format: `config_backup_YYYYMMDD_HHMMSS.json`
- Keeps last N backups

### 3. **Provider Fallback Rules**

Define fallback providers if primary goes down:

```json
{
  "fallback_rules": [
    {
      "enabled": true,
      "primary_provider": "ollama-local",
      "fallback_providers": ["ollama-remote"],
      "on_timeout": true,
      "on_error": true
    }
  ]
}
```

### 4. **Auto-Select Mode**

Let agent automatically select best provider:

```json
{
  "auto_select_enabled": true,
  "auto_select_strategy": "round-robin",
  "provider_priority": ["ollama-local", "ollama-remote"]
}
```

---

## Web Dashboard Walkthrough

### Dashboard Tab
- **System Status**: Green if any provider online, red otherwise
- **Active Providers**: Shows online providers count
- **Total Models**: Count of available models across all providers
- **Provider Cards**: Status of each provider
- **Models List**: Available models with provider attribution

### Configuration Tab
- **Providers Management**: 
  - List of configured providers
  - Quick test buttons
  - Delete buttons
  - Add new provider form
- **System Settings**:
  - Refresh interval adjustment
  - Timeout configuration
  - Log level selection
  - Debug mode toggle
- **Configuration Export**:
  - Export to JSON
  - Export to YAML (requires pyyaml)

### Commands Tab
- **Command Input**: Enter natural language commands
- **Execute Button**: Run command
- **Help Button**: Show available commands
- **Example Commands**: Quick buttons for common commands
- **Command Response**: Displays result with success/failure status

---

## File Structure

```
local_llm_hub/
├── main.py                          # FastAPI app entry point
├── config.json                      # Active configuration
├── config.example.json              # Example configuration
├── requirements.txt                 # Python dependencies
│
├── config/                          # Configuration management
│   ├── __init__.py
│   ├── models.py                   # Pydantic config models
│   └── config_manager.py           # File I/O & persistence
│
├── agents/                          # NLP and command handling
│   ├── __init__.py
│   ├── command_parser.py           # Intent recognition
│   └── command_executor.py         # Command execution
│
├── api/                             # REST API routes
│   ├── __init__.py
│   └── config_routes.py            # Configuration endpoints
│
├── providers/                       # LLM provider implementations
│   ├── __init__.py
│   ├── base.py                     # Abstract base provider
│   └── ollama.py                   # Ollama provider implementation
│
├── services/                        # Business logic
│   ├── __init__.py
│   └── model_manager.py            # Provider orchestration
│
├── templates/                       # Web UI
│   └── index.html                  # Dashboard (3 tabs)
│
└── .config_backups/                # Backup configs (auto)
```

---

## Troubleshooting

### Issue: Configuration not persisting
**Solution**: Check file permissions on `config.json`. Ensure write access.

### Issue: Provider not connecting
**Solution**: Test via **Configuration** → **Test Provider** button. Check endpoint and port.

### Issue: Commands not recognized
**Solution**: Check syntax. Use **Help** button for examples. Common format: `"verb provider_type [params]"`

### Issue: API timeout
**Solution**: Increase `request_timeout` in **System Settings** or via `/api/config`.

---

## Future Enhancements

- [ ] Remote provider management (OpenAI, Hugging Face, etc.)
- [ ] Configuration version history / rollback
- [ ] Real-time configuration reload (WebSocket)
- [ ] Multi-user authentication
- [ ] AI-powered configuration recommendations
- [ ] Advanced monitoring and metrics
- [ ] Configuration templates and presets

---

## Summary

The LLM Hub Configuration Agent provides:

✅ **No-Code Configuration** - Web UI for non-technical users  
✅ **Natural Language Interface** - Write commands in plain English  
✅ **REST API** - Programmatic configuration management  
✅ **File-Based Persistence** - Version-control friendly JSON configs  
✅ **Dynamic Provider Management** - Add/remove providers without restart  
✅ **Automatic Backups** - Never lose configuration  
✅ **Validation** - Pydantic-based schema validation  
✅ **Environment Variables** - Secure credential handling  

Enjoy the enhanced LLM Hub! 🚀
