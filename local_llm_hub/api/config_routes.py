"""Configuration API endpoints."""

import logging
from typing import Dict, Any, Optional, List
from fastapi import APIRouter, HTTPException, Body
from pydantic import BaseModel, Field
from config.models import AppConfig, ProviderConfig, ModelConfig
from config.config_manager import ConfigManager
from services.model_manager import ModelManager
from agents.command_parser import CommandParser
from agents.command_executor import CommandExecutor

logger = logging.getLogger(__name__)

# Request/Response models
class CommandRequest(BaseModel):
    """Natural language command request."""
    command: str = Field(..., min_length=1, description="Natural language command")


class CommandResponse(BaseModel):
    """Command execution response."""
    success: bool
    message: str
    intent: Optional[str] = None
    entities: Optional[Dict[str, str]] = None


class ConfigValidationRequest(BaseModel):
    """Configuration validation request."""
    config: Dict[str, Any]


class ProviderTestRequest(BaseModel):
    """Provider connectivity test request."""
    provider_name: str


class ProviderTestResponse(BaseModel):
    """Provider connectivity test response."""
    success: bool
    provider_name: str
    status: str
    models_count: int = 0
    models: List[str] = []
    message: str = ""


def create_config_routes(config_manager: ConfigManager, model_manager: ModelManager) -> APIRouter:
    """
    Create configuration API routes.
    
    Args:
        config_manager: ConfigManager instance
        model_manager: ModelManager instance
        
    Returns:
        APIRouter with all configuration endpoints
    """
    router = APIRouter()
    command_parser = CommandParser()
    command_executor = CommandExecutor(config_manager, model_manager)
    
    # ==================== CONFIGURATION ENDPOINTS ====================
    
    @router.get("/api/config", response_model=AppConfig)
    async def get_config():
        """Get current configuration."""
        try:
            config = config_manager.load_or_default()
            return config
        except Exception as e:
            logger.error(f"Error loading config: {e}")
            raise HTTPException(status_code=400, detail=str(e))
    
    @router.post("/api/config/save", response_model=Dict[str, str])
    async def save_config(body: Dict[str, Any] = Body(...)):
        """Save configuration."""
        try:
            config = AppConfig(**body)
            config_manager.save(config)
            return {"message": "Configuration saved successfully"}
        except ValueError as e:
            raise HTTPException(status_code=400, detail=f"Invalid configuration: {str(e)}")
        except Exception as e:
            logger.error(f"Error saving config: {e}")
            raise HTTPException(status_code=500, detail=str(e))
    
    @router.post("/api/config/validate", response_model=Dict[str, Any])
    async def validate_config(request: ConfigValidationRequest):
        """Validate configuration without saving."""
        try:
            config = config_manager.validate(request.config)
            return {"valid": True, "message": "Configuration is valid"}
        except ValueError as e:
            return {"valid": False, "message": f"Validation error: {str(e)}"}
    
    @router.get("/api/config/schema", response_model=Dict[str, Any])
    async def get_config_schema():
        """Get JSON schema for configuration form generation."""
        try:
            schema = config_manager.get_schema()
            return schema
        except Exception as e:
            logger.error(f"Error getting schema: {e}")
            raise HTTPException(status_code=500, detail=str(e))
    
    # ==================== COMMAND EXECUTION ====================
    
    @router.post("/api/command", response_model=CommandResponse)
    async def execute_command(request: CommandRequest):
        """Execute natural language command."""
        try:
            # Parse command
            parsed = command_parser.parse(request.command)
            
            if not parsed:
                return CommandResponse(
                    success=False,
                    message="Could not understand command. Try 'help' for examples.",
                    intent=None,
                    entities=None
                )
            
            # Execute command
            success, message = await command_executor.execute(parsed)
            
            return CommandResponse(
                success=success,
                message=message,
                intent=parsed.intent,
                entities=parsed.entities
            )
        except Exception as e:
            logger.error(f"Error executing command: {e}")
            raise HTTPException(status_code=500, detail=str(e))
    
    @router.get("/api/command/help", response_model=CommandResponse)
    async def get_command_help():
        """Get help for available commands."""
        examples = CommandParser.get_example_commands()
        return CommandResponse(
            success=True,
            message="Available Commands:\n" + "\n".join([f"• {cmd}" for cmd in examples]),
            intent="help"
        )
    
    # ==================== PROVIDER MANAGEMENT ====================
    
    @router.post("/api/providers/test", response_model=ProviderTestResponse)
    async def test_provider(request: ProviderTestRequest):
        """Test provider connectivity and list models."""
        try:
            provider = model_manager.get_provider_by_name(request.provider_name)
            if not provider:
                raise HTTPException(status_code=404, detail=f"Provider '{request.provider_name}' not found")
            
            is_available = await provider.is_available()
            
            if is_available:
                models = await provider.list_models()
                return ProviderTestResponse(
                    success=True,
                    provider_name=request.provider_name,
                    status="Online",
                    models_count=len(models),
                    models=models,
                    message=f"Provider is online with {len(models)} model(s)"
                )
            else:
                return ProviderTestResponse(
                    success=False,
                    provider_name=request.provider_name,
                    status="Offline",
                    message="Provider is offline or unreachable"
                )
        except HTTPException:
            raise
        except Exception as e:
            logger.error(f"Error testing provider: {e}")
            return ProviderTestResponse(
                success=False,
                provider_name=request.provider_name,
                status="Error",
                message=f"Test failed: {str(e)}"
            )
    
    @router.get("/api/providers", response_model=Dict[str, Any])
    async def list_providers():
        """List all configured providers."""
        try:
            providers = []
            for provider in model_manager.providers:
                providers.append({
                    "name": provider.name,
                    "type": provider.config.type,
                    "endpoint": provider.config.endpoint,
                    "port": provider.config.port,
                    "enabled": provider.config.enabled,
                    "timeout": provider.config.timeout
                })
            return {"providers": providers, "count": len(providers)}
        except Exception as e:
            logger.error(f"Error listing providers: {e}")
            raise HTTPException(status_code=500, detail=str(e))
    
    @router.post("/api/providers/add", response_model=Dict[str, str])
    async def add_provider(config: ProviderConfig):
        """Add a new provider."""
        try:
            # Check for duplicates
            if model_manager.get_provider_by_name(config.name):
                raise HTTPException(status_code=400, detail=f"Provider '{config.name}' already exists")
            
            # Add to manager
            if not model_manager.add_provider(config):
                raise HTTPException(status_code=400, detail="Failed to create provider")
            
            # Save to config file
            current_config = config_manager.load_or_default()
            current_config.providers.append(config)
            config_manager.save(current_config)
            
            return {"message": f"Provider '{config.name}' added successfully"}
        except HTTPException:
            raise
        except Exception as e:
            logger.error(f"Error adding provider: {e}")
            raise HTTPException(status_code=500, detail=str(e))
    
    @router.delete("/api/providers/{provider_name}", response_model=Dict[str, str])
    async def delete_provider(provider_name: str):
        """Delete a provider."""
        try:
            if not model_manager.get_provider_by_name(provider_name):
                raise HTTPException(status_code=404, detail=f"Provider '{provider_name}' not found")
            
            # Remove from manager
            model_manager.remove_provider(provider_name)
            
            # Remove from config file
            current_config = config_manager.load_or_default()
            current_config.providers = [p for p in current_config.providers if p.name != provider_name]
            config_manager.save(current_config)
            
            return {"message": f"Provider '{provider_name}' deleted successfully"}
        except HTTPException:
            raise
        except Exception as e:
            logger.error(f"Error deleting provider: {e}")
            raise HTTPException(status_code=500, detail=str(e))
    
    # ==================== SYSTEM INFO ====================
    
    @router.get("/api/info", response_model=Dict[str, Any])
    async def get_system_info():
        """Get system information."""
        try:
            config = config_manager.load_or_default()
            scan_result = await model_manager.scan_environment()
            
            return {
                "app_name": config.app_name,
                "app_version": config.version,
                "debug": config.debug,
                "providers_total": len(model_manager.providers),
                "providers_online": sum(1 for p in scan_result['providers'] if p['status'] == 'Online'),
                "models_available": len(scan_result['models'])
            }
        except Exception as e:
            logger.error(f"Error getting system info: {e}")
            raise HTTPException(status_code=500, detail=str(e))
    
    return router
