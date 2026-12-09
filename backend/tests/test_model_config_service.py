import unittest
from unittest.mock import MagicMock

from app.services.model_config_service import ModelConfigService


class ModelConfigServiceTests(unittest.TestCase):
    def test_minimax_catalog_and_configured_m4_model(self) -> None:
        service = ModelConfigService()
        service.env_var_service = MagicMock()
        service.env_var_service.get_system_env_map.return_value = {
            "DEFAULT_MODEL": "MiniMax-M4",
            "MODEL_LIST": "MiniMax-M2.5",
        }

        config = service.get_model_config(MagicMock(), "user")
        provider = next(p for p in config.providers if p.provider_id == "minimax")

        self.assertIn(("MiniMax-M4", "MiniMax M4"), provider.known_models)
        self.assertEqual(config.default_model, "MiniMax-M4")
        self.assertEqual(config.model_list, ["MiniMax-M4", "MiniMax-M2.5"])
        self.assertEqual(provider.models[0].display_name, "MiniMax M4")
