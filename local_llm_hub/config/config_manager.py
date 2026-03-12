"""Configuration file management and persistence."""

import json
import os
from pathlib import Path
from typing import Optional
import shutil
from datetime import datetime

from config.models import AppConfig


class ConfigManager:
    """Manages configuration file I/O, loading, and saving."""
    
    def __init__(self, config_file: str = "config.json", backup_on_write: bool = True):
        """
        Initialize ConfigManager.
        
        Args:
            config_file: Path to configuration JSON file
            backup_on_write: Whether to create backups before writing
        """
        self.config_file = Path(config_file)
        self.backup_on_write = backup_on_write
        self.backup_dir = self.config_file.parent / ".config_backups"
    
    def load(self) -> AppConfig:
        """
        Load configuration from file.
        
        Returns:
            AppConfig object parsed from JSON
            
        Raises:
            FileNotFoundError: If config file doesn't exist
            ValueError: If config is invalid
        """
        if not self.config_file.exists():
            raise FileNotFoundError(f"Configuration file not found: {self.config_file}")
        
        try:
            with open(self.config_file, 'r') as f:
                data = json.load(f)
            config = AppConfig(**data)
            return config
        except json.JSONDecodeError as e:
            raise ValueError(f"Invalid JSON in config file: {e}")
        except Exception as e:
            raise ValueError(f"Config validation error: {e}")
    
    def load_or_default(self, default: Optional[AppConfig] = None) -> AppConfig:
        """
        Load configuration, or return default if file doesn't exist.
        
        Args:
            default: Default AppConfig to return if file missing
            
        Returns:
            Loaded or default AppConfig
        """
        try:
            return self.load()
        except FileNotFoundError:
            if default is None:
                default = AppConfig()
            return default
    
    def save(self, config: AppConfig) -> Path:
        """
        Save configuration to file.
        
        Args:
            config: AppConfig object to save
            
        Returns:
            Path to saved file
        """
        # Create backup if file exists and backup is enabled
        if self.backup_on_write and self.config_file.exists():
            self._create_backup()
        
        # Create parent directories if needed
        self.config_file.parent.mkdir(parents=True, exist_ok=True)
        
        # Write config as formatted JSON
        with open(self.config_file, 'w') as f:
            json.dump(config.model_dump(), f, indent=2)
        
        return self.config_file
    
    def _create_backup(self) -> Path:
        """Create timestamped backup of current config file."""
        self.backup_dir.mkdir(parents=True, exist_ok=True)
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        backup_path = self.backup_dir / f"config_backup_{timestamp}.json"
        shutil.copy2(self.config_file, backup_path)
        return backup_path
    
    def validate(self, config_data: dict) -> AppConfig:
        """
        Validate configuration data without saving.
        
        Args:
            config_data: Dictionary to validate
            
        Returns:
            Validated AppConfig object
            
        Raises:
            ValueError: If validation fails
        """
        try:
            return AppConfig(**config_data)
        except Exception as e:
            raise ValueError(f"Config validation error: {e}")
    
    def get_schema(self) -> dict:
        """
        Get JSON schema for configuration.
        
        Returns:
            JSON schema dictionary for form generation
        """
        return AppConfig.model_json_schema()
    
    def merge_with_env(self, config: AppConfig) -> AppConfig:
        """
        Merge configuration with environment variables.
        
        Supports environment variable injection in string fields with ${VAR_NAME} syntax.
        
        Args:
            config: AppConfig to merge
            
        Returns:
            Modified AppConfig with env vars resolved
        """
        config_dict = config.model_dump()
        self._resolve_env_vars(config_dict)
        return AppConfig(**config_dict)
    
    @staticmethod
    def _resolve_env_vars(obj: dict) -> None:
        """Recursively resolve environment variables in dictionary."""
        for key, value in list(obj.items()):
            if isinstance(value, str):
                # Support ${VAR_NAME} syntax
                if "${" in value and "}" in value:
                    obj[key] = os.path.expandvars(value)
            elif isinstance(value, dict):
                ConfigManager._resolve_env_vars(value)
            elif isinstance(value, list):
                for i, item in enumerate(value):
                    if isinstance(item, dict):
                        ConfigManager._resolve_env_vars(item)
                    elif isinstance(item, str) and "${" in item:
                        value[i] = os.path.expandvars(item)
    
    def export_json(self, config: AppConfig, indent: int = 2) -> str:
        """Export config as formatted JSON string."""
        return json.dumps(config.model_dump(), indent=indent)
    
    def export_yaml(self, config: AppConfig) -> str:
        """Export config as YAML string (requires pyyaml)."""
        try:
            import yaml
            return yaml.dump(config.model_dump(), default_flow_style=False)
        except ImportError:
            raise ImportError("PyYAML is required for YAML export. Install with: pip install pyyaml")
