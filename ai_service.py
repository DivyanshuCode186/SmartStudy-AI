"""The ONLY file that talks to the AI company. The API key never leaves this file."""
import json
import os
import re

import config
import pricing

SETUP_MESSAGE = (
    "AI is not set up yet.\n\n"
    "1. In the SmartStudyAI folder, copy `.env.example` to a new file named `.env`.\n"
    "2. Open `.env` in Notepad and put your key after `ANTHROPIC_API_KEY=` (Anthropic) "
    "or `GEMINI_API_KEY=` (Google Gemini, has a free tier).\n"
    "3. Save it and restart the app (close the black window, then run it again)."
)


class AINotConfigured(Exception):
    """No usable API key or SDK. The message tells the student what to do."""


class AIError(Exception):
    """The AI call failed or returned something unusable."""


def is_configured():
    name = "GEMINI_API_KEY" if config.AI_PROVIDER == "gemini" else "ANTHROPIC_API_KEY"
    return bool(os.environ.get(name, "").strip())


def parse_json(text):
    """Pull the JSON object out of the AI reply (it may add ``` fences or chatter)."""
    text = re.sub(r"```(?:json)?", "", text)
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end <= start:
        raise AIError("The AI reply did not contain JSON.")
    try:
        data = json.loads(text[start:end + 1])
    except json.JSONDecodeError as error:
        raise AIError("The AI reply was not valid JSON.") from error
    if not isinstance(data, dict):
        raise AIError("The AI reply had the wrong shape.")
    return data


class AnthropicAI:
    """ask_json(...) sends a prompt and returns (data_dict, usage_dict)."""

    def __init__(self):
        if not is_configured():
            raise AINotConfigured(SETUP_MESSAGE)
        try:
            import anthropic
        except ImportError as error:
            raise AINotConfigured("A package is missing. Run: pip install -r requirements.txt") from error
        self._anthropic = anthropic
        self._client = anthropic.Anthropic(
            api_key=os.environ["ANTHROPIC_API_KEY"].strip(),
            max_retries=3, timeout=config.AI_TIMEOUT_SECONDS)

    def ask_json(self, system, user, model, max_tokens):
        sdk = self._anthropic
        try:
            response = self._client.messages.create(
                model=model, max_tokens=max_tokens, system=system,
                messages=[{"role": "user", "content": user}])
        except sdk.AuthenticationError as error:
            raise AINotConfigured("The API key was rejected. Check ANTHROPIC_API_KEY in your .env file.") from error
        except sdk.NotFoundError as error:
            raise AINotConfigured(f"The model name '{model}' was not found. Check GENERATION_MODEL / "
                                  "VERIFICATION_MODEL in your .env file.") from error
        except sdk.RateLimitError as error:
            raise AIError("The AI service is busy or your usage limit was reached. Try again later.") from error
        except sdk.APIConnectionError as error:
            raise AIError("Could not reach the AI service. Check your internet connection.") from error
        except sdk.APIStatusError as error:
            raise AIError(f"The AI service returned an error (code {error.status_code}).") from error

        if response.stop_reason == "max_tokens":
            raise AIError("The AI reply was cut off. Try fewer questions.")
        text = "".join(block.text for block in response.content if block.type == "text")
        usage = {"input_tokens": response.usage.input_tokens,
                 "output_tokens": response.usage.output_tokens}
        usage["cost"] = pricing.cost_for(model, usage["input_tokens"], usage["output_tokens"])
        return parse_json(text), usage



class GeminiAI:
    """Google Gemini over plain HTTPS (no extra package). Same ask_json(...) as AnthropicAI."""
    URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"

    def __init__(self):
        if not is_configured():
            raise AINotConfigured(SETUP_MESSAGE)
        self._key = os.environ["GEMINI_API_KEY"].strip()

    def ask_json(self, system, user, model, max_tokens):
        import urllib.error
        import urllib.request
        generation = {"maxOutputTokens": max_tokens, "responseMimeType": "application/json"}
        if "2.5-flash" in model:
            generation["thinkingConfig"] = {"thinkingBudget": 0}   # thinking tokens would eat the reply budget
        elif model.startswith("gemini-3"):
            generation["maxOutputTokens"] = max_tokens * 3         # leave room for the model's thinking tokens
        body = {"systemInstruction": {"parts": [{"text": system}]},
                "contents": [{"role": "user", "parts": [{"text": user}]}],
                "generationConfig": generation}
        request = urllib.request.Request(
            self.URL.format(model=model), data=json.dumps(body).encode("utf-8"), method="POST",
            headers={"Content-Type": "application/json", "x-goog-api-key": self._key})
        try:
            with urllib.request.urlopen(request, timeout=config.AI_TIMEOUT_SECONDS) as reply:
                data = json.loads(reply.read().decode("utf-8"))
        except urllib.error.HTTPError as error:
            if error.code in (400, 401, 403):
                try:
                    detail = json.loads(error.read().decode("utf-8"))["error"]["message"][:200]
                except Exception:
                    detail = ""
                raise AINotConfigured("Google rejected the request (code %d). Check GEMINI_API_KEY in your .env "
                                      "file, and that the Gemini API is allowed for that key. %s"
                                      % (error.code, detail)) from error
            if error.code == 404:
                raise AINotConfigured(f"The model name '{model}' was not found. Check GENERATION_MODEL / "
                                      "VERIFICATION_MODEL in your .env file.") from error
            if error.code == 429:
                raise AIError("The free Gemini limit was reached for now. Wait a minute (or until tomorrow) "
                              "and try again.") from error
            raise AIError(f"The AI service returned an error (code {error.code}).") from error
        except (urllib.error.URLError, TimeoutError, OSError) as error:
            raise AIError("Could not reach the AI service. Check your internet connection.") from error
        except ValueError as error:
            raise AIError("The AI service sent an unreadable reply.") from error

        candidates = data.get("candidates") or []
        if not candidates:
            raise AIError("The AI returned no answer (it may have refused the text). Try different notes.")
        candidate = candidates[0]
        if candidate.get("finishReason") == "MAX_TOKENS":
            raise AIError("The AI reply was cut off. Try fewer questions.")
        text = "".join(part.get("text", "") for part in (candidate.get("content") or {}).get("parts", []))
        meta = data.get("usageMetadata") or {}
        usage = {"input_tokens": int(meta.get("promptTokenCount", 0)),
                 "output_tokens": int(meta.get("candidatesTokenCount", 0)) + int(meta.get("thoughtsTokenCount", 0))}
        usage["cost"] = pricing.cost_for(model, usage["input_tokens"], usage["output_tokens"])
        return parse_json(text), usage


def make_ai():
    """The AI client for the provider chosen in .env (default: Anthropic)."""
    return GeminiAI() if config.AI_PROVIDER == "gemini" else AnthropicAI()
