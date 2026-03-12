"""Natural language command parser for configuration."""

import re
import logging
from typing import Dict, List, Optional, Tuple
from dataclasses import dataclass

logger = logging.getLogger(__name__)


@dataclass
class ParsedCommand:
    """Parsed command intent and entities."""
    intent: str
    entities: Dict[str, str]
    raw_command: str
    confidence: float = 1.0


class CommandParser:
    """Parse natural language commands for configuration."""
    
    # Intent patterns (regex patterns for intent detection)
    INTENT_PATTERNS = {
        # Provider management
        "add_provider": [
            r"(?:add|create|register)\s+(?:a\s+)?(\w+)(?:\s+provider)?(?:\s+on\s+port\s+(\d+))?",
            r"(?:add|create)\s+(?:a\s+)?(\w+)\s+(?:at|on)\s+([^\s,]+)(?:\s+:\s*(\d+))?",
        ],
        "remove_provider": [
            r"(?:remove|delete|unregister)\s+(?:provider\s+)?(\S+)",
            r"(?:remove|delete)\s+(?:the\s+)?(\S+)\s+provider",
        ],
        "update_provider": [
            r"(?:update|edit|change)\s+(?:provider\s+)?(\S+)\s+(?:endpoint|url)\s+(?:to\s+)?([^\s,]+)",
            r"(?:update|edit)\s+(\S+)\s+port\s+(?:to\s+)?(\d+)",
        ],
        "list_providers": [
            r"(?:list|show|get)\s+(?:all\s+)?providers",
            r"(?:what\s+)?providers?\s+(?:are\s+(?:available|configured))?",
        ],
        "test_provider": [
            r"(?:test|check|ping)\s+(?:provider\s+)?(\S+)",
            r"(?:is|check\s+if)\s+(\S+)\s+(?:is\s+)?(?:alive|online|available)",
        ],
        # Model settings
        "set_model_param": [
            r"set\s+(\w+)\s+(?:for\s+|to\s+)?(?:model\s+)?(\S+)\s+(?:to\s+)?([^\s,]+)",
            r"(?:change|update)\s+(?:the\s+)?(\w+)\s+(?:for\s+)?(?:model\s+)?(\S+)\s+to\s+([^\s,]+)",
        ],
        # System settings
        "set_system_param": [
            r"set\s+(?:system\s+)?(\w+)\s+(?:to\s+)?([^\s,]+)",
            r"(?:change|update)\s+(?:system|app)\s+(\w+)\s+to\s+([^\s,]+)",
        ],
        # Query commands
        "describe_config": [
            r"(?:show|describe|get|display)\s+(?:the\s+)?(?:current\s+)?config(?:uration)?",
            r"(?:what\s+is\s+)?(?:the\s+)?(?:current\s+)?config(?:uration)?",
        ],
        "help": [
            r"(?:help|what\s+(?:commands\s+)?can\s+i|list\s+(?:all\s+)?commands)",
        ],
    }
    
    def __init__(self):
        """Initialize command parser."""
        self.compiled_patterns = self._compile_patterns()
    
    @staticmethod
    def _compile_patterns() -> Dict[str, List[re.Pattern]]:
        """Compile regex patterns for faster matching."""
        compiled = {}
        for intent, patterns in CommandParser.INTENT_PATTERNS.items():
            compiled[intent] = [re.compile(p, re.IGNORECASE) for p in patterns]
        return compiled
    
    def parse(self, command: str) -> Optional[ParsedCommand]:
        """
        Parse natural language command.
        
        Args:
            command: Natural language command string
            
        Returns:
            ParsedCommand with intent and entities, or None if parsing fails
        """
        command = command.strip()
        
        # Try each intent
        for intent, patterns in self.compiled_patterns.items():
            for pattern in patterns:
                match = pattern.search(command)
                if match:
                    entities = self._extract_entities(intent, match, command)
                    return ParsedCommand(
                        intent=intent,
                        entities=entities,
                        raw_command=command,
                        confidence=0.9
                    )
        
        return None
    
    @staticmethod
    def _extract_entities(intent: str, match, command: str) -> Dict[str, str]:
        """
        Extract entities from regex match.
        
        Args:
            intent: The intent that matched
            match: The regex match object
            command: Original command string
            
        Returns:
            Dictionary of extracted entities
        """
        entities = {}
        groups = match.groups()
        
        if intent == "add_provider":
            if len(groups) >= 1:
                entities["provider_type"] = groups[0]
            if len(groups) >= 2 and groups[1]:
                entities["port"] = groups[1]
            if len(groups) >= 3 and groups[2]:
                entities["endpoint"] = groups[2]
        
        elif intent == "remove_provider":
            if len(groups) >= 1:
                entities["provider_name"] = groups[0]
        
        elif intent == "update_provider":
            if len(groups) >= 1:
                entities["provider_name"] = groups[0]
            if len(groups) >= 2:
                if intent.endswith("_port"):
                    entities["port"] = groups[1]
                else:
                    entities["endpoint"] = groups[1]
            if len(groups) >= 3:
                entities["port"] = groups[2]
        
        elif intent == "test_provider":
            if len(groups) >= 1:
                entities["provider_name"] = groups[0]
        
        elif intent == "set_model_param":
            if len(groups) >= 1:
                entities["param_name"] = groups[0]
            if len(groups) >= 2:
                entities["model_name"] = groups[1]
            if len(groups) >= 3:
                entities["param_value"] = groups[2]
        
        elif intent == "set_system_param":
            if len(groups) >= 1:
                entities["param_name"] = groups[0]
            if len(groups) >= 2:
                entities["param_value"] = groups[1]
        
        return entities
    
    @staticmethod
    def get_example_commands() -> List[str]:
        """Get example commands for help/documentation."""
        return [
            "Add ollama provider on port 11435",
            "Remove ollama-local",
            "List providers",
            "Test ollama-local",
            "Set temperature to 0.8 for llama2",
            "Show configuration",
            "Help",
        ]
