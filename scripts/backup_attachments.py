"""Strict attachment tar validation, shared by backup/restore and offline tests."""
import hashlib
import io
import re
import tarfile

NAME = re.compile(r"[0-9a-f]{32}\.(?:webp|png|jpg|pdf)\Z")


def attachment_index(raw: bytes) -> dict:
    files = {}
    seen = set()
    with tarfile.open(fileobj=io.BytesIO(raw), mode="r:") as archive:
        for member in archive:
            if member.name in seen:
                raise ValueError("Duplicate attachment archive entry")
            seen.add(member.name)
            if member.name == "attachments" and member.isdir():
                continue
            prefix, separator, name = member.name.partition("/")
            if prefix != "attachments" or separator != "/" or not NAME.fullmatch(name) or not member.isfile() or member.issym() or member.islnk():
                raise ValueError("Unsafe attachment archive entry")
            if member.size < 0 or member.size > len(raw):
                raise ValueError("Invalid attachment archive size")
            value = archive.extractfile(member).read()
            files[name] = {"byte_size": len(value), "sha256": hashlib.sha256(value).hexdigest()}
    return files


def verify_attachment_rows(index: dict, rows: list):
    for row in rows:
        name = row["storage_name"]
        if not NAME.fullmatch(name) or name not in index:
            raise ValueError("Active attachment is missing from the backup")
        actual = index[name]
        if actual["byte_size"] != row["byte_size"] or actual["sha256"] != row["sha256"]:
            raise ValueError("Active attachment bytes do not match their database metadata")


def empty_attachments() -> bytes:
    stream = io.BytesIO()
    with tarfile.open(fileobj=stream, mode="w") as archive:
        root = tarfile.TarInfo("attachments")
        root.type = tarfile.DIRTYPE
        root.mode = 0o700
        archive.addfile(root)
    return stream.getvalue()


ATTACHMENT_EXPORT = r'''import os,pathlib,re,sys,tarfile
root=pathlib.Path(os.environ.get('ATTACHMENT_DIR','/data/attachments'))
root.mkdir(parents=True,exist_ok=True)
if root.is_symlink(): raise ValueError('Unsafe attachment store')
with tarfile.open(fileobj=sys.stdout.buffer,mode='w|') as archive:
 archive.add(root,arcname='attachments',recursive=False)
 for path in sorted(root.iterdir()):
  if path.is_symlink() or not path.is_file() or not re.fullmatch(r'[0-9a-f]{32}\.(webp|png|jpg|pdf)',path.name): raise ValueError('Unsafe attachment store entry')
  archive.add(path,arcname='attachments/'+path.name,recursive=False)
'''

ATTACHMENT_RESTORE = r'''import os,pathlib,re,sys,tarfile,io
root=pathlib.Path(os.environ.get('ATTACHMENT_DIR','/data/attachments'))
root.mkdir(parents=True,exist_ok=True)
if root.is_symlink(): raise ValueError('Unsafe attachment store')
pattern=re.compile(r'[0-9a-f]{32}\.(webp|png|jpg|pdf)\Z')
files={}
seen=set()
with tarfile.open(fileobj=io.BytesIO(sys.stdin.buffer.read()),mode='r:') as archive:
 for member in archive:
  if member.name in seen: raise ValueError('Duplicate archive entry')
  seen.add(member.name)
  if member.name=='attachments' and member.isdir(): continue
  prefix,separator,name=member.name.partition('/')
  if prefix!='attachments' or separator!='/' or not pattern.fullmatch(name) or not member.isfile() or member.issym() or member.islnk(): raise ValueError('Unsafe attachment archive')
  files[name]=archive.extractfile(member).read()
existing=list(root.iterdir())
for path in existing:
 if path.is_symlink() or not path.is_file() or not pattern.fullmatch(path.name): raise ValueError('Unsafe attachment store entry')
for path in existing: path.unlink()
for name,value in files.items():
 with (root/name).open('xb') as output: output.write(value)
 (root/name).chmod(0o600)
'''
