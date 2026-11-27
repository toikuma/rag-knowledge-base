import logging
from pathlib import Path

from .config import get_settings

logger = logging.getLogger(__name__)


class S3Store:
    def __init__(self):
        settings = get_settings()
        self.enabled = bool(settings.s3_endpoint)
        self.bucket = settings.s3_bucket
        self.public_url = settings.s3_public_url.rstrip("/")
        if not self.enabled:
            return
        import boto3
        from botocore.config import Config

        self.client = boto3.client(
            "s3",
            endpoint_url=settings.s3_endpoint,
            aws_access_key_id=settings.s3_access_key,
            aws_secret_access_key=settings.s3_secret_key,
            config=Config(signature_version="s3v4", retries={"max_attempts": 3}),
        )
        self._ensure_bucket()
        self._ensure_cors(settings.cors_origins)

    def _ensure_bucket(self):
        try:
            self.client.head_bucket(Bucket=self.bucket)
        except Exception:
            self.client.create_bucket(Bucket=self.bucket)
            logger.info("created bucket %s", self.bucket)

    def _ensure_cors(self, origins: str):
        rules = [
            {
                "AllowedOrigins": [o.strip() for o in origins.split(",") if o.strip()],
                "AllowedMethods": ["GET", "HEAD"],
                "AllowedHeaders": ["*"],
                "ExposeHeaders": ["Content-Length", "Content-Range", "Accept-Ranges", "ETag"],
                "MaxAgeSeconds": 3600,
            }
        ]
        try:
            self.client.put_bucket_cors(Bucket=self.bucket, CORSConfiguration={"CORSRules": rules})
            logger.info("bucket cors configured")
        except Exception as e:
            if "NotImplemented" in str(e):
                logger.info(
                    "MinIO 不支持 PutBucketCors，使用服务端 CORS 配置"
                    "（默认放行所有源，可用 MINIO_API_CORS_ALLOW_ORIGIN 收紧）"
                )
            else:
                logger.warning("put_bucket_cors failed: %s", e)

    def upload_pdf(self, doc_id: str, data: bytes):
        if not self.enabled:
            return
        self.client.put_object(
            Bucket=self.bucket, Key=f"{doc_id}/source.pdf", Body=data, ContentType="application/pdf"
        )

    def presigned_url(self, doc_id: str, expires: int = 3600) -> str:
        url = self.client.generate_presigned_url(
            "get_object",
            Params={"Bucket": self.bucket, "Key": f"{doc_id}/source.pdf"},
            ExpiresIn=expires,
        )
        if self.public_url:
            from urllib.parse import urlsplit, urlunsplit

            parts = urlsplit(url)
            public = urlsplit(self.public_url)
            url = urlunsplit((public.scheme, public.netloc, parts.path, parts.query, ""))
        return url

    def has_object(self, doc_id: str) -> bool:
        try:
            self.client.head_object(Bucket=self.bucket, Key=f"{doc_id}/source.pdf")
            return True
        except Exception:
            return False


_store = None


def get_s3store() -> S3Store:
    global _store
    if _store is None:
        _store = S3Store()
    return _store


def document_url(doc_id: str, expires: int = 3600) -> str:
    settings = get_settings()
    store = get_s3store()
    if store.enabled and store.has_object(doc_id):
        return store.presigned_url(doc_id, expires)
    return f"{settings.service_public_url.rstrip('/')}/api/documents/{doc_id}/file"


def migrate_local_files(doc_dirs: list[Path]):
    store = get_s3store()
    if not store.enabled:
        return
    for d in doc_dirs:
        pdf = d / "source.pdf"
        if pdf.exists() and not store.has_object(d.name):
            store.upload_pdf(d.name, pdf.read_bytes())
            logger.info("migrated %s to s3", d.name)
