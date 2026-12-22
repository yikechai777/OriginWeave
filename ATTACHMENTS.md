# Version images and supporting documents

Migration `e128_attachments` stores version-linked metadata in `record_attachments`. Both compose deployments persist blobs in the API's `/data/attachments` volume. The signer and web service have no file-store mount.

Save a draft before uploading files through its workspace form. Product images accept PNG, JPEG and WebP; reports and certificates also accept PDF. Uploads default to private: only the original uploader and administrators can read private files. Public files become accessible when that passport version is publicly available. A GTIN transfer does not grant the new owner access to previous private files or drafts.

Uploads and removals require the current `expected_revision` and only affect active drafts. They increment the draft revision. Creating a revision copies file metadata and shares unchanged blobs; private files are copied only for their uploader. Published and withdrawn version files cannot be edited. Deleting a draft reference preserves any other version that uses the same blob.

Defaults: 5 MB per file, 10 files per version, 50 MB per product owner's products, 1 GB and 5000 physical files per deployment. Environment names are `ATTACHMENT_MAX_FILE_BYTES`, `ATTACHMENT_MAX_RECORD_FILES`, `ATTACHMENT_MAX_OWNER_BYTES`, `ATTACHMENT_MAX_TOTAL_BYTES`, `ATTACHMENT_MAX_TOTAL_FILES` and `ATTACHMENT_DIR`. PostgreSQL transaction locks serialize quota checks across API processes. Interrupted uploads can leave unreferenced files; these still count against the physical storage limit and are included in backups.

Images must decode successfully and contain at most 20 megapixels. They are resized to at most 2400 pixels on either axis and re-encoded as WebP without input metadata. PDF checks cover its header and closing marker; they are not malware scanning or proof of document authenticity. PDFs are always downloaded, with `nosniff` and sandbox headers. Documents may contain confidential text or metadata; review their contents before choosing public visibility.

Each download checks its SHA-256 and size before returning bytes. Filenames never determine storage paths. Public files and metadata disappear from public access after the associated identity is withdrawn, including access through older releases. Owners and authorized staff retain their historical management access.

The passport JSON chain commitment does not include uploaded file bytes. The displayed file fingerprint supports integrity checks; it does not imply a separate blockchain commitment or independent certification.

API: `POST /api/dpp/{record_id}/attachments` receives raw file bytes, an encoded `X-Filename` header and `expected_revision`, `kind`, `visibility` query parameters. `GET /api/dpp/{record_id}/attachments` lists authorized metadata. `GET /api/attachments/{id}/file` retrieves authorized bytes. `DELETE /api/attachments/{id}` receives `{expected_revision}`. See the draft UI for these actions and `scripts/backup_restore.py` for format 2 encrypted business backups containing both file blobs and database metadata.
