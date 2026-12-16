
import json
import urllib.error
import urllib.request

from bohrium.config import (
    API_URL,
    HEALTH_URL,
    TEMPERATURE,
    TOP_P,
    MAX_TOKENS,
    REQUEST_TIMEOUT,
)


class LLMClient:
    def is_available(self):
        try:
            request = urllib.request.Request(HEALTH_URL)
            with urllib.request.urlopen(request, timeout=3) as response:
                return response.status == 200
        except (OSError, urllib.error.URLError):
            return False

    def _payload(self, messages, stream=False):
        return {
            "messages": messages,
            "temperature": TEMPERATURE,
            "top_p": TOP_P,
            "max_tokens": MAX_TOKENS,
            "stream": stream,
        }

    def generate(self, messages):
        payload = self._payload(messages, stream=False)

        request = urllib.request.Request(
            API_URL,
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )

        try:
            with urllib.request.urlopen(
                request, timeout=REQUEST_TIMEOUT
            ) as response:
                result = json.loads(response.read().decode("utf-8"))

            return result["choices"][0]["message"]["content"].strip()

        except urllib.error.HTTPError as error:
            details = error.read().decode("utf-8", errors="replace")
            raise RuntimeError(
                f"LLM API error ({error.code}): {details}"
            ) from error

        except urllib.error.URLError as error:
            raise RuntimeError(
                f"Не вдалося підключитися до llama-server: {error}"
            ) from error

        except (KeyError, IndexError, json.JSONDecodeError) as error:
            raise RuntimeError(
                f"Некоректна відповідь моделі: {error}"
            ) from error

    def generate_stream(self, messages):
        payload = self._payload(messages, stream=True)

        request = urllib.request.Request(
            API_URL,
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Accept": "text/event-stream",
            },
            method="POST",
        )

        try:
            with urllib.request.urlopen(
                request, timeout=REQUEST_TIMEOUT
            ) as response:
                for raw_line in response:
                    line = raw_line.decode("utf-8", errors="replace").strip()

                    if not line or not line.startswith("data:"):
                        continue

                    data = line[5:].strip()

                    if data == "[DONE]":
                        break

                    try:
                        event = json.loads(data)
                    except json.JSONDecodeError:
                        continue

                    choices = event.get("choices", [])
                    if not choices:
                        continue

                    delta = choices[0].get("delta", {})
                    content = delta.get("content")

                    if isinstance(content, str) and content:
                        yield content

        except urllib.error.HTTPError as error:
            details = error.read().decode("utf-8", errors="replace")
            raise RuntimeError(
                f"LLM API error ({error.code}): {details}"
            ) from error

        except urllib.error.URLError as error:
            raise RuntimeError(
                f"Не вдалося підключитися до llama-server: {error}"
            ) from error
