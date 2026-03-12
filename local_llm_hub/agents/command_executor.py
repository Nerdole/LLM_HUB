"""Execute parsed commands on configuration."""

import logging
from typing import Dict, Any, Tuple, Optional
from agents.command_parser import ParsedCommand
from config.config_manager import ConfigManager
from config.models import AppConfig, ProviderConfig, ModelConfig
from services.model_manager import ModelManager

logger = logging.getLogger(__name__)


class CommandExecutor:
    """Execute parsed commands and update configuration."""
    
    def __init__(self, config_manager: ConfigManager, model_manager: ModelManager):
        """
        Initialize command executor.
        
        Args:
            config_manager: ConfigManager instance for persistence
            model_manager: ModelManager instance for provider management
        """
        self.config_manager = config_manager
        self.model_manager = model_manager
    
    async def execute(self, parsed_cmd: ParsedCommand) -> Tuple[bool, str]:
        """
        Execute a parsed command.
        
        Args:
            parsed_cmd: ParsedCommand object
            
        Returns:
            Tuple of (success: bool, message: str)
        """
        try:
            if parsed_cmd.intent == "add_provider":
                return await self._handle_add_provider(parsed_cmd.entities)
            
            elif parsed_cmd.intent == "remove_provider":
                return await self._handle_remove_provider(parsed_cmd.entities)
            
            elif parsed_cmd.intent == "update_provider":
                return await self._handle_update_provider(parsed_cmd.entities)
            
            elif parsed_cmd.intent == "test_provider":
                return await self._handle_test_provider(parsed_cmd.entities)
            
            elif parsed_cmd.intent == "list_providers":
                return await self._handle_list_providers()
            
            elif parsed_cmd.intent == "set_model_param":
                return await self._handle_set_model_param(parsed_cmd.entities)
            
            elif parsed_cmd.intent == "set_system_param":
                return await self._handle_set_system_param(parsed_cmd.entities)
            
            elif parsed_cmd.intent == "describe_config":
                return await self._handle_describe_config()
            
            elif parsed_cmd.intent == "help":
                return self._handle_help()
            
            else:
                return False, f"Unknown intent: {parsed_cmd.intent}"
        
        except Exception as e:
            logger.error(f"Error executing command: {e}")
            return False, f"Error executing command: {str(e)}"
    
    async def _handle_add_provider(self, entities: Dict[str, str]) -> Tuple[bool, str]:
        """Handle add provider command."""
        provider_type = entities.get("provider_type", "").lower()
        port = entities.get("port", "")
        endpoint = entities.get("endpoint", "localhost")
        
        if not provider_type:
            return False, "Provider type is required (e.g., 'ollama')"
        
        # Validate provider type
        if provider_type not in self.model_manager.PROVIDER_TYPES:
            return False, f"Unknown provider type: {provider_type}. Supported: {list(self.model_manager.PROVIDER_TYPES.keys())}"
        
        # Create provider name from type and port
        provider_name = f"{provider_type}-{port or 'local'}"
        
        # Convert port to int if provided
        port_int = None
        if port:
            try:
                port_int = int(port)
            except ValueError:
                return False, f"Invalid port number: {port}"
        
        # Create provider config
        provider_cfg = ProviderConfig(
            name=provider_name,
            type=provider_type,
            enabled=True,
            endpoint=endpoint,
            port=port_int
        )
        
        # Try to add provider
        if not self.model_manager.add_provider(provider_cfg):
            return False, f"Failed to add provider {provider_name}"
        
        # Save to config file
        try:
            config = self.config_manager.load_or_default()
            config.providers.append(provider_cfg)
            self.config_manager.save(config)
            return True, f"Provider '{provider_name}' added successfully"
        except Exception as e:
            # Rollback the provider addition
            self.model_manager.remove_provider(provider_name)
            return False, f"Failed to save configuration: {str(e)}"
    
    async def _handle_remove_provider(self, entities: Dict[str, str]) -> Tuple[bool, str]:
        """Handle remove provider command."""
        provider_name = entities.get("provider_name")
        
        if not provider_name:
            return False, "Provider name is required"
        
        # Remove from manager
        if not self.model_manager.remove_provider(provider_name):
            return False, f"Provider '{provider_name}' not found"
        
        # Remove from config file
        try:
            config = self.config_manager.load_or_default()
            config.providers = [p for p in config.providers if p.name != provider_name]
            self.config_manager.save(config)
            return True, f"Provider '{provider_name}' removed successfully"
        except Exception as e:
            return False, f"Failed to save configuration: {str(e)}"
    
    async def _handle_update_provider(self, entities: Dict[str, str]) -> Tuple[bool, str]:
        """Handle update provider command."""
        provider_name = entities.get("provider_name")
        new_endpoint = entities.get("endpoint")
        new_port = entities.get("port")
        
        if not provider_name:
            return False, "Provider name is required"
        
        try:
            config = self.config_manager.load_or_default()
            provider_cfg = None
            
            for p in config.providers:
                if p.name == provider_name:
                    provider_cfg = p
                    break
            
            if not provider_cfg:
                return False, f"Provider '{provider_name}' not found in configuration"
            
            # Update fields
            if new_endpoint:
                provider_cfg.endpoint = new_endpoint
            if new_port:
                try:
                    provider_cfg.port = int(new_port)
                except ValueError:
                    return False, f"Invalid port number: {new_port}"
            
            # Re-initialize provider in manager
            self.model_manager.remove_provider(provider_name)
            self.model_manager.add_provider(provider_cfg)
            
            # Save config
            self.config_manager.save(config)
            return True, f"Provider '{provider_name}' updated successfully"
        
        except Exception as e:
            return False, f"Failed to update provider: {str(e)}"
    
    async def _handle_test_provider(self, entities: Dict[str, str]) -> Tuple[bool, str]:
        """Handle test provider command."""
        provider_name = entities.get("provider_name")
        
        if not provider_name:
            return False, "Provider name is required"
        
        provider = self.model_manager.get_provider_by_name(provider_name)
        if not provider:
            return False, f"Provider '{provider_name}' not found"
        
        try:
            is_available = await provider.is_available()
            if is_available:
                models = await provider.list_models()
                return True, f"Provider '{provider_name}' is online with {len(models)} model(s): {', '.join(models[:5])}"
            else:
                return False, f"Provider '{provider_name}' is offline or unreachable"
        except Exception as e:
            return False, f"Test failed for '{provider_name}': {str(e)}"
    
    async def _handle_list_providers(self) -> Tuple[bool, str]:
        """Handle list providers command."""
        if not self.model_manager.providers:
            return True, "No providers configured"
        
        provider_list = []
        for provider in self.model_manager.providers:
            provider_list.append(
                f"• {provider.name} ({provider.config.type}) - {provider.config.endpoint}:{provider.config.port}"
            )
        
        return True, "Configured Providers:\n" + "\n".join(provider_list)
    
    async def _handle_set_model_param(self, entities: Dict[str, str]) -> Tuple[bool, str]:
        """Handle set model parameter command."""
        param_name = entities.get("param_name", "").lower()
        model_name = entities.get("model_name")
        param_value = entities.get("param_value")
        
        if not all([param_name, model_name, param_value]):
            return False, "Model name, parameter name, and value required"
        
        try:
            config = self.config_manager.load_or_default()
            updated = False
            
            for provider_cfg in config.providers:
                for model_cfg in provider_cfg.models:
                    if model_cfg.name == model_name:
                        # Set the parameter
                        if param_name == "temperature":
                            model_cfg.temperature = float(param_value)
                        elif param_name == "max_tokens":
                            model_cfg.max_tokens = int(param_value)
                        elif param_name == "top_p":
                            model_cfg.top_p = float(param_value)
                        elif param_name == "top_k":
                            model_cfg.top_k = int(param_value)
                        else:
                            if model_cfg.custom_params is None:
                                model_cfg.custom_params = {}
                            model_cfg.custom_params[param_name] = param_value
                        updated = True
            
            if not updated:
                return False, f"Model '{model_name}' not found or no configuration"
            
            self.config_manager.save(config)
            return True, f"Set {param_name}={param_value} for model '{model_name}'"
        
        except ValueError as e:
            return False, f"Invalid parameter value: {str(e)}"
        except Exception as e:
            return False, f"Failed to set model parameter: {str(e)}"
    
    async def _handle_set_system_param(self, entities: Dict[str, str]) -> Tuple[bool, str]:
        """Handle set system parameter command."""
        param_name = entities.get("param_name", "").lower()
        param_value = entities.get("param_value")
        
        if not all([param_name, param_value]):
            return False, "Parameter name and value required"
        
        try:
            config = self.config_manager.load_or_default()
            
            # Map parameter names to config attributes
            if param_name == "refresh_interval":
                config.system.refresh_interval = int(param_value)
            elif param_name == "timeout":
                config.system.request_timeout = int(param_value)
            elif param_name == "debug":
                config.system.enable_debug = param_value.lower() in ["true", "yes", "1"]
            elif param_name == "cache":
                config.system.cache_enabled = param_value.lower() in ["true", "yes", "1"]
            else:
                return False, f"Unknown system parameter: {param_name}"
            
            self.config_manager.save(config)
            return True, f"Set system {param_name}={param_value}"
        
        except ValueError as e:
            return False, f"Invalid parameter value: {str(e)}"
        except Exception as e:
            return False, f"Failed to set system parameter: {str(e)}"
    
    async def _handle_describe_config(self) -> Tuple[bool, str]:
        """Handle describe config command."""
        try:
            config = self.config_manager.load_or_default()
            json_str = self.config_manager.export_json(config)
            return True, f"Current Configuration:\n{json_str}"
        except Exception as e:
            return False, f"Failed to retrieve configuration: {str(e)}"
    
    @staticmethod
    def _handle_help() -> Tuple[bool, str]:
        """Handle help command."""
        examples = [
            "add ollama provider on port 11435",
            "remove ollama-local",
            "list providers",
            "test ollama-local",
            "set temperature to 0.8 for llama2",
            "show configuration",
        ]
        
        help_text = "Available Commands:\n" + "\n".join([f"• {cmd}" for cmd in examples])
        return True, help_text
