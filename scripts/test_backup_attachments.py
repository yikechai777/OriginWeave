import hashlib
import io
import tarfile
import unittest
from scripts.backup_attachments import attachment_index, empty_attachments, verify_attachment_rows

NAME = 'a' * 32 + '.webp'


def archive(entries):
    stream = io.BytesIO()
    with tarfile.open(fileobj=stream, mode='w') as output:
        for name, value, kind in entries:
            item = tarfile.TarInfo(name)
            item.type = kind
            if kind == tarfile.REGTYPE:
                item.size = len(value)
                output.addfile(item, io.BytesIO(value))
            else:
                item.linkname = '/outside'
                output.addfile(item)
    return stream.getvalue()


class AttachmentBackupTest(unittest.TestCase):
    def test_shared_metadata_and_orphans_are_validated(self):
        raw = archive([('attachments/'+NAME, b'file', tarfile.REGTYPE), ('attachments/'+'b'*32+'.pdf', b'orphan', tarfile.REGTYPE)])
        index = attachment_index(raw)
        row = {'storage_name': NAME, 'byte_size': 4, 'sha256': hashlib.sha256(b'file').hexdigest()}
        verify_attachment_rows(index, [row, row])
        self.assertEqual(len(index), 2)

    def test_unsafe_paths_links_and_duplicates_are_rejected(self):
        for name, kind in [('attachments/../outside',tarfile.REGTYPE),('/attachments/'+NAME,tarfile.REGTYPE),('attachments/'+NAME,tarfile.SYMTYPE),('attachments/'+NAME,tarfile.LNKTYPE),('attachments/sub/'+NAME,tarfile.REGTYPE),('attachments/ABC.webp',tarfile.REGTYPE)]:
            with self.subTest(name=name,kind=kind), self.assertRaises(ValueError):
                attachment_index(archive([(name,b'x',kind)]))
        with self.assertRaises(ValueError):
            attachment_index(archive([('attachments/'+NAME,b'a',tarfile.REGTYPE),('attachments/'+NAME,b'b',tarfile.REGTYPE)]))

    def test_missing_or_changed_file_fails(self):
        row = {'storage_name': NAME, 'byte_size': 4, 'sha256': hashlib.sha256(b'file').hexdigest()}
        for index in [{},{NAME:{'byte_size':5,'sha256':row['sha256']}},{NAME:{'byte_size':4,'sha256':'0'*64}}]:
            with self.assertRaises(ValueError): verify_attachment_rows(index,[row])

    def test_legacy_empty_store(self):
        self.assertEqual(attachment_index(empty_attachments()),{})
        verify_attachment_rows({},[])


if __name__=='__main__': unittest.main()
