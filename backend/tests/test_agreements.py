import unittest
from unittest.mock import AsyncMock, patch

from tests import test_workflows
from agent import VowtrailAgent
from app.closing import ClosingState, affirmative
from app.voice_intent import primary_feature
from app.workspace import AgreementDetails, Record, Responsibility, save, search


class AgreementTests(unittest.TestCase):
    def test_primary_routes(self):
        cases={
            'So client told me he will share website content and images by Wednesday. Once received I will deliver a first version next Monday.':'agreement',
            'My manager said he will arrange the testing team, and I will handle development.':'agreement',
            'The recruiter promised to share interview feedback by Friday.':'agreement',
            'The university said the certificate should be ready in ten days.':'agreement',
            'The bank representative said they will close the loan once I submit the form.':'agreement',
            'My client changed the delivery date we agreed on to Friday.':'agreement',
            'The vendor will send the parts tomorrow.':'agreement',
            'I need to submit the development report by Friday.':'commitment',
            'I want to become an AI Engineer in six months.':'goal',
            'Create a reusable checklist for deploying my FastAPI application.':'playbook',
            'My manager wants me to take another project. Can I manage it with my existing workload?':'preflight',
        }
        for phrase,kind in cases.items():
            with self.subTest(phrase=phrase): self.assertEqual(primary_feature(phrase),kind)

    def test_confirmation_words(self):
        for phrase in ('Yes','Save it','Go ahead'):
            self.assertTrue(affirmative(phrase))
        for phrase in ('Great','Maybe','Yes, but change the deadline','No'):
            self.assertFalse(affirmative(phrase))

    def test_structured_agreement_idempotent_and_private(self):
        details=AgreementDetails(parties=['Client','User'],responsibilities=[Responsibility(party='Client',action='Provide website content and images',deadline='Wednesday'),Responsibility(party='User',action='Begin development after receiving materials; deliver first version',deadline='next Monday')],deliverables=['Website first version'],deadlines=['Wednesday','next Monday'],dependencies=['Development starts after materials arrive'],confirmation='unconfirmed',statement_type='understanding',evidence='User-reported client conversation')
        record=Record(kind='agreement',title='Website Development Agreement',source='Client told me he will share content by Wednesday',body='Website development responsibilities',draft_id='test-agreement-1',agreement_details=details)
        first=save('agreement-user',record)
        second=save('agreement-user',record)
        self.assertEqual(first['id'],second['id'])
        self.assertEqual(len([r for r in search('agreement-user') if r['draft_id']==record.draft_id]),1)
        self.assertFalse(any(r['id']==first['id'] for r in search('different-user')))
        self.assertEqual(first['agreement_details']['responsibilities'][0]['deadline'],'Wednesday')
        self.assertEqual(first['agreement_details']['confirmation'],'unconfirmed')
        changed=Record(**{k:v for k,v in first.items() if k in Record.model_fields})
        changed.agreement_details.confirmation='reported_confirmed'
        updated=save('agreement-user',changed,first['id'],first['revision'])
        self.assertEqual(updated['id'],first['id'])
        self.assertEqual(updated['revision'],2)

    def test_correction_discards_pending_goal(self):
        agent=VowtrailAgent.__new__(VowtrailAgent)
        agent.pending=[]
        agent.closing=ClosingState()
        agent.change_review=ClosingState()
        agent.save_review=ClosingState()
        agent.save_target=None
        goal=Record(kind='goal',title='Website Development Plan',draft_id='draft-correction')
        agent.stage('workspace',goal,goal.title)
        agreement=Record(kind='agreement',title='Website Development Agreement',draft_id='new-draft')
        with patch.object(VowtrailAgent,'latest_user',return_value=('turn-2',"Actually, it's a context agreement")):
            agent.stage('workspace',agreement,agreement.title)
        self.assertEqual(len(agent.pending),1)
        self.assertEqual(agent.pending[0][1].kind,'agreement')
        self.assertEqual(agent.pending[0][1].draft_id,'draft-correction')

    def test_confirmation_correction_updates_same_unsaved_agreement(self):
        agent=VowtrailAgent.__new__(VowtrailAgent)
        agent.pending=[]
        agent.closing=ClosingState()
        agent.change_review=ClosingState()
        first=Record(kind='agreement',title='Website Understanding',draft_id='stable-draft',source='Client said materials by Wednesday')
        agent.stage('workspace',first,first.title)
        revised=Record(kind='agreement',title='Confirmed Website Agreement',draft_id='other-draft',source='They are confirmed')
        with patch.object(VowtrailAgent,'latest_user',return_value=('correction','They are confirmed')):
            agent.stage('workspace',revised,revised.title)
        self.assertEqual(len(agent.pending),1)
        self.assertEqual(agent.pending[0][1].draft_id,'stable-draft')
        self.assertIn('Client said materials by Wednesday',agent.pending[0][1].source)


class AgreementSaveTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.agent=VowtrailAgent.__new__(VowtrailAgent)
        self.agent.user_id='voice-agreement-user'
        self.agent.pending=[]
        self.agent.save_review=ClosingState()
        self.agent.save_target=None
        self.record=Record(kind='agreement',title='Client Delivery Agreement',draft_id='voice-agreement-draft',body='Client will send files')
        self.agent.pending=[('workspace',self.record,self.record.title)]
        self.agent.save_target=self.record.draft_id
        self.agent.save_review.request('request-turn')

    async def test_yes_saves_once_and_repeated_yes_does_not_duplicate(self):
        with patch.object(VowtrailAgent,'session_valid',new=AsyncMock(return_value=True)), patch.object(VowtrailAgent,'latest_user',return_value=('answer-turn','Yes')):
            result=await self.agent.confirm_saves(None)
            again=await self.agent.confirm_saves(None)
        self.assertIn('Verified saved agreement',result)
        self.assertIn('not confirmed',again)
        self.assertEqual(len([x for x in search(self.agent.user_id) if x['draft_id']==self.record.draft_id]),1)

    async def test_persistence_failure_remains_unsaved(self):
        with patch.object(VowtrailAgent,'session_valid',new=AsyncMock(return_value=True)), patch.object(VowtrailAgent,'latest_user',return_value=('answer-turn','Save it')), patch('agent.save',side_effect=RuntimeError('database unavailable')):
            result=await self.agent.confirm_saves(None)
        self.assertIn('could not verify',result)
        self.assertEqual(len(self.agent.pending),1)
        self.assertFalse(any(x['draft_id']==self.record.draft_id for x in search(self.agent.user_id)))


if __name__=='__main__': unittest.main()
