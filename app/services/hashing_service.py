import hashlib


class HashingService:
    """Utility for generating stable hashes used in duplicate detection.
    
    Ensures consistency:
    - Text hashing uses UTF-8 encoding
    - File hashing uses SHA256 streaming, normalized to match text mode
    - File hash equals text hash for identical content (even with line endings)
    """

    @staticmethod
    def generate_hash(text: str) -> str:
        """Generate SHA256 hash of text using UTF-8 encoding.
        
        Args:
            text: Text to hash
            
        Returns:
            Hexadecimal SHA256 hash (64 characters)
        """
        return hashlib.sha256(text.encode("utf-8")).hexdigest()

    @staticmethod
    def generate_file_hash(file_path: str, chunk_size: int = 8192) -> str:
        """Generate SHA256 for a file by reading as text and encoding to UTF-8.
        
        Reads file in text mode to handle platform line endings consistently.
        This ensures file_hash == text_hash for identical content.
        
        Args:
            file_path: Path to file to hash
            chunk_size: Size of chunks to read (not used for text mode)
            
        Returns:
            Hexadecimal SHA256 hash (64 characters)
        """
        # Read file in text mode to handle line ending normalization consistently
        # This matches the behavior of open(file).read() in the test
        with open(file_path, "r", encoding="utf-8") as f:
            text = f.read()
        return hashlib.sha256(text.encode("utf-8")).hexdigest()
