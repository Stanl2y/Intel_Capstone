from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    project_name: str = "capstone-ai-eval"
    api_prefix: str = "/api"
    database_url: str = Field(default="postgresql+psycopg://postgres:postgres@db:5432/capstone", alias="DATABASE_URL")
    upload_dir: str = Field(default="/data/uploads", alias="UPLOAD_DIR")
    cors_origins: str = Field(default="http://localhost:3000", alias="CORS_ORIGINS")
    gemini_api_key: str = Field(default="", alias="GEMINI_API_KEY")
    gemini_base_url: str = Field(default="https://generativelanguage.googleapis.com", alias="GEMINI_BASE_URL")
    gemini_endpoint_path: str = Field(default="", alias="GEMINI_ENDPOINT_PATH")
    gemini_auth_mode: str = Field(default="auto", alias="GEMINI_AUTH_MODE")
    gemini_model: str = Field(default="gemini-3-flash-preview", alias="GEMINI_MODEL")
    gemini_timeout_seconds: int = Field(default=180, alias="GEMINI_TIMEOUT_SECONDS")
    gemini_max_source_chars: int = Field(default=12000, alias="GEMINI_MAX_SOURCE_CHARS")
    gemini_max_output_tokens: int = Field(default=16384, alias="GEMINI_MAX_OUTPUT_TOKENS")
    gemini_batch_size: int = Field(default=4, alias="GEMINI_BATCH_SIZE")
    cohere_api_key: str = Field(default="", alias="COHERE_API_KEY")
    cohere_model: str = Field(default="command-a-03-2025", alias="COHERE_MODEL")
    qwen_tts_model_path: str = Field(default="", alias="QWEN_TTS_MODEL_PATH")
    qwen_tts_device_map: str = Field(default="auto", alias="QWEN_TTS_DEVICE_MAP")
    qwen_tts_dtype: str = Field(default="bfloat16", alias="QWEN_TTS_DTYPE")
    qwen_tts_attn_implementation: str = Field(default="sdpa", alias="QWEN_TTS_ATTN_IMPLEMENTATION")
    qwen_tts_language: str = Field(default="ko", alias="QWEN_TTS_LANGUAGE")
    qwen_tts_x_vector_only_mode: bool = Field(default=False, alias="QWEN_TTS_X_VECTOR_ONLY_MODE")
    allow_browser_tts_fallback: bool = Field(default=True, alias="ALLOW_BROWSER_TTS_FALLBACK")
    whisper_model_size: str = Field(default="", alias="WHISPER_MODEL_SIZE")
    whisper_device: str = Field(default="auto", alias="WHISPER_DEVICE")
    whisper_compute_type: str = Field(default="int8", alias="WHISPER_COMPUTE_TYPE")


settings = Settings()
