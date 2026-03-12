import httpx
import json
import logging
from typing import AsyncGenerator, List, Dict
from .base import BaseLLMProvider
from config.models import ProviderConfig

logger = logging.getLogger(__name__)


class OllamaProvider(BaseLLMProvider):
    """Ollama LLM provider."""
    
    def __init__(self, config: ProviderConfig):
        """
        Initialize Ollama provider with configuration.
        
        Args:
            config: ProviderConfig object with Ollama settings
        """
        super().__init__(config)
        
        # Build base URL from endpoint and port
        endpoint = config.endpoint
        if config.port:
            # If endpoint doesn't have protocol, add http://
            if not endpoint.startswith(("http://", "https://")):
                endpoint = f"http://{endpoint}"
            # Ensure port is included
            if ":" not in endpoint.split("//")[1]:  # Avoid replacing port already in URL
                base_url = f"{endpoint}:{config.port}"
            else:
                base_url = endpoint
        else:
            # No port specified, use endpoint as-is
            if not endpoint.startswith(("http://", "https://")):
                base_url = f"http://{endpoint}:11434"
            else:
                base_url = endpoint
        
        self.base_url = base_url
        self.client = httpx.AsyncClient(
            base_url=self.base_url,
            timeout=float(config.timeout),
            verify=config.verify_ssl
        )

    async def is_available(self) -> bool:
        """Check if Ollama provider is available."""
        try:
            response = await self.client.get("/")
            logger.info(f"Ollama ({self.name}) root response: {response.status_code}")
            return response.status_code == 200
        except httpx.ConnectError as e:
            logger.error(f"Cannot connect to Ollama ({self.name}): {e}")
            return False
        except Exception as e:
            logger.error(f"Ollama ({self.name}) check failed: {e}")
            return False

    async def list_models(self) -> List[str]:
        """List available models from Ollama."""
        try:
            response = await self.client.get("/api/tags")
            logger.info(f"Ollama ({self.name}) /api/tags response: {response.status_code}")
            if response.status_code == 200:
                data = response.json()
                models = data.get("models", [])
                logger.info(f"Found models in {self.name}: {[m['name'] for m in models]}")
                return [m["name"] for m in models]
            return []
        except Exception as e:
            logger.error(f"Failed to list models from {self.name}: {e}")
            return []

    async def chat(self, model: str, messages: List[Dict[str, str]]) -> str:
        """Send chat request to Ollama model."""
        try:
            # Get model-specific config if available
            model_cfg = self.get_model_config(model)
            
            # Build payload with model settings
            payload = {
                "model": model,
                "messages": messages,
                "stream": False,
            }
            
            # Add model-specific parameters
            if model_cfg:
                if model_cfg.temperature is not None:
                    payload["temperature"] = model_cfg.temperature
                if model_cfg.top_p is not None:
                    payload["top_p"] = model_cfg.top_p
                if model_cfg.top_k is not None:
                    payload["top_k"] = model_cfg.top_k
                if model_cfg.repeat_penalty is not None:
                    payload["repeat_penalty"] = model_cfg.repeat_penalty
                # Add any custom params
                if model_cfg.custom_params:
                    payload.update(model_cfg.custom_params)
            
            response = await self.client.post("/api/chat", json=payload)
            return response.json().get("message", {}).get("content", "")
        except Exception as e:
            logger.error(f"Chat request failed for {self.name}/{model}: {e}")
            return ""

    async def chat_stream(self, model: str, messages: List[Dict[str, str]]) -> AsyncGenerator[str, None]:
        """Stream chat response from Ollama token by token."""
        model_cfg = self.get_model_config(model)
        payload: dict = {
            "model": model,
            "messages": messages,
            "stream": True,
        }
        if model_cfg:
            if model_cfg.temperature is not None:
                payload["temperature"] = model_cfg.temperature
            if model_cfg.top_p is not None:
                payload["top_p"] = model_cfg.top_p
            if model_cfg.top_k is not None:
                payload["top_k"] = model_cfg.top_k
            if model_cfg.repeat_penalty is not None:
                payload["repeat_penalty"] = model_cfg.repeat_penalty
            if model_cfg.custom_params:
                payload.update(model_cfg.custom_params)
        try:
            async with self.client.stream("POST", "/api/chat", json=payload) as response:
                async for line in response.aiter_lines():
                    if line.strip():
                        try:
                            data = json.loads(line)
                            content = data.get("message", {}).get("content", "")
                            if content:
                                yield content
                            if data.get("done"):
                                return
                        except json.JSONDecodeError:
                            pass
        except Exception as e:
            logger.error(f"Stream chat failed for {self.name}/{model}: {e}")
            yield f"\n[Error: {e}]"

