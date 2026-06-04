import unittest

from model_use.llm.openai import OpenAILLM, _provider_response_format
from model_use.model import ModelError


class ModelProviderTests(unittest.TestCase):
    def test_real_llm_requires_api_key(self):
        model = OpenAILLM(
            {
                "provider": "qwen",
                "model": "qwen-plus",
                "url": "https://dashscope.aliyuncs.com/compatible-mode/v1/chat/completions",
                "api_key": "",
            }
        )

        with self.assertRaises(ModelError) as error:
            model.get_response({"messages": [{"role": "user", "content": "hi"}]})

        self.assertIn("api_key", str(error.exception))

    def test_json_object_response_format_is_provider_compatible(self):
        response_format = {
            "type": "json_object",
            "schema": {"type": "object", "properties": {"final_response": {"type": "string"}}},
        }

        self.assertEqual(_provider_response_format(response_format), {"type": "json_object"})


if __name__ == "__main__":
    unittest.main()
