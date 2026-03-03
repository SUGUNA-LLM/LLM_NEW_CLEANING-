import re

class TextCleaningService:
    """Service for deep cleaning of extracted text (emojis, junk symbols, etc.)."""

    def __init__(self):
        # Pattern for emojis and other non-BMP characters
        self.emoji_pattern = re.compile(
            "["
            "\U00010000-\U0010ffff"
            "]",
            flags=re.UNICODE
        )
        
        # Pattern for allowed characters: 
        # \w: Letters and Numbers (Unicode)
        # \s: Whitespace
        # \u0900-\u097F: Devanagari range (includes combining marks)
        # Punctuation: .,;:\-\(\)\/!\?\"'\[\]\{\}\&\@\#\*\$\%\^\-\_\+\=\|
        self.allowed_pattern = re.compile(
            r"[^\w\s\.,;:\-\(\)\/!\?\"'\[\]\{\}\&\@\u0900-\u097F\u0980-\u09FF\u0A00-\u0A7F\u0A80-\u0AFF\u0B00-\u0B7F\u0B80-\u0BFF\u0C00-\u0C7F\u0C80-\u0CFF\u0D00-\u0D7F]", 
            re.UNICODE
        )

    def clean(self, text: str) -> str:
        if not text:
            return ""

        # 1. Remove emojis
        text = self.emoji_pattern.sub("", text)

        # 2. Remove unwanted symbols (allow only letters, numbers, basic punctuation, spaces, newlines)
        text = self.allowed_pattern.sub("", text)

        # 3. Remove repeated symbols
        text = re.sub(r"\*+", "", text)
        text = re.sub(r"\#+", "", text)
        text = re.sub(r"\$+", "", text)

        # 4. Normalize whitespace
        # Collapsing multiple spaces/tabs into one, but preserving newlines
        text = re.sub(r"[ \t]+", " ", text)
        # Collapse multiple newlines into max two (optional, but keeps structure)
        text = re.sub(r"\n\s*\n", "\n\n", text)

        return text.strip()
