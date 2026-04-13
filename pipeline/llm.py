import logging
import os

OPENAI_API_KEY = os.getenv('OPENAI_API_KEY')

try:
    import openai
except Exception:
    openai = None


class LLMClient:
    def __init__(self, model=None):
        # read model and limits from environment, with sensible defaults
        self.model = model or os.getenv('OPENAI_MODEL', 'gpt-4o-mini')
        # maximum chars to send in a single prompt (to limit request size)
        self.max_input_chars = int(os.getenv('OPENAI_MAX_INPUT_CHARS', '4000'))
        # default maximum tokens for the model response
        self.default_max_tokens = int(os.getenv('OPENAI_MAX_TOKENS', '256'))
        # optional system prompt override
        self.system_prompt = os.getenv(
            'OPENAI_SYSTEM_PROMPT',
            'You are a helpful legal assistant that summarizes Portuguese legal text, providing citations when present.'
        )

        if openai:
            openai.api_key = OPENAI_API_KEY

    def summarize(self, text, max_tokens=None):
        """Summarize `text` using the configured model. Input and output sizes are capped by env vars.

        Returns an empty string on error or if OpenAI client is not available.
        """
        if not openai:
            logging.warning('openai package not installed; skipping summarize')
            return ''

        # apply configured caps
        max_tokens = int(max_tokens) if max_tokens is not None else self.default_max_tokens
        # enforce an upper bound to avoid very large responses
        max_tokens = min(max_tokens, int(os.getenv('OPENAI_MAX_TOKENS_UPPER', '1024')))

        if not text:
            return ''

        # trim input to configured maximum characters
        input_text = text[: self.max_input_chars]

        try:
            resp = openai.ChatCompletion.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": self.system_prompt},
                    {"role": "user", "content": f"Resuma o trecho a seguir de forma concisa e liste eventuais referências legais encontradas:\n\n{input_text}"},
                ],
                max_tokens=max_tokens,
                temperature=0.0,
            )
            return resp['choices'][0]['message']['content'].strip()
        except Exception:
            logging.exception('LLM summarize error')
            return ''
