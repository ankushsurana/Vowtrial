import unittest
from fastapi import HTTPException
from tests import test_workflows
from app.workspace import Record, save, search
from app.voice_actions import prepare, apply
from app.main import db, now


class VoiceActionTests(unittest.TestCase):
    def test_workspace_edit_delete_and_stale_review(self):
        for kind in ('goal','playbook','context','agreement','draft'):
            original=save('voice-editor',Record(kind=kind,title='Original '+kind,body='Keep this'))
            proposal=prepare('voice-editor',kind,original['id'],'edit',{'title':'Revised '+kind})
            self.assertEqual(next(r for r in search('voice-editor') if r['id']==original['id'])['title'],'Original '+kind)
            with self.assertRaises(HTTPException):prepare('other-user',kind,original['id'],'delete')
            result=apply('voice-editor',proposal)
            self.assertTrue(result['verified'])
            self.assertEqual(next(r for r in search('voice-editor') if r['id']==original['id'])['body'],'Keep this')
            with self.assertRaises(HTTPException):apply('voice-editor',proposal)
            deletion=prepare('voice-editor',kind,original['id'],'delete')
            self.assertTrue(apply('voice-editor',deletion)['verified'])
            self.assertFalse(any(r['id']==original['id'] for r in search('voice-editor')))

    def test_commitment_edit_delete_is_private(self):
        with db() as c:
            c.execute('INSERT INTO commitments VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)',
                      ('voice-edit-commitment','voice-editor',None,None,'Call tomorrow',None,'Asia/Kolkata','open','firm','I will call','confirmed',now(),now()))
        proposal=prepare('voice-editor','commitment','voice-edit-commitment','edit',{'title':'Call Friday','due_at':'2026-12-18T10:00:00+05:30'})
        with self.assertRaises(HTTPException):apply('other-user',proposal)
        self.assertTrue(apply('voice-editor',proposal)['verified'])
        with db() as c:
            row=c.execute('SELECT title,due_at FROM commitments WHERE id=?',('voice-edit-commitment',)).fetchone()
        self.assertEqual(row['title'],'Call Friday')
        self.assertEqual(row['due_at'],'2026-12-18T10:00:00+05:30')
        deletion=prepare('voice-editor','commitment','voice-edit-commitment','delete')
        self.assertTrue(apply('voice-editor',deletion)['verified'])
