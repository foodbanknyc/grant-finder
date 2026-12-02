import unittest
from unittest.mock import patch
import collect

class CollectorTests(unittest.TestCase):
    def item(self,title,description='',eligibility='Nonprofit organizations'):
        x=collect.base('Federal','test',title,None,'2028-01-01T12:00:00-05:00','https://www.grants.gov/')
        x.update(description=description,eligibility=eligibility,detail_status='read');return x
    def test_description_match_not_title_gate(self):
        x=collect.classify(self.item('Community Innovation Fund','Supports emergency food distribution and food banks.'))
        self.assertEqual(x['fit'],'Possible fit')
    def test_operational_program_kept(self):
        x=collect.classify(self.item('Facility improvement grants','Purchase warehouse equipment'))
        self.assertEqual(x['fit'],'Possible fit')
    def test_restricted_eligibility_ranked_not_deleted(self):
        x=collect.classify(self.item('Food assistance','For schools','State governments'))
        self.assertEqual(x['fit'],'Unlikely fit');self.assertEqual(x['id'],'test')
    def test_generic_federal_technology_not_match(self):
        x=collect.classify(self.item('Science instruments','Funding for technology and equipment'))
        self.assertEqual(x['fit'],'Unlikely fit')
    def test_cyber_training_not_match(self):
        x=collect.classify(self.item('Training-based Workforce Development for Advanced Cyberinfrastructure','Workforce training'))
        self.assertEqual(x['fit'],'Unlikely fit')
    def test_stretch_partnership_all_sources(self):
        for source in ['Federal','NYC','NYS']:
            x=self.item('Community nutrition and workforce capacity','Job training and nutrition','State governments')
            x['source']=source
            self.assertEqual(collect.classify(x)['fit'],'Possible fit')
            self.assertIn('partner',x['why'])
    def test_missing_deadline_needs_check(self):
        self.assertEqual(collect.window_status(None),'Check window')
    def test_closed(self):
        self.assertEqual(collect.window_status('2020-01-01T00:00:00-05:00'),'Closed')
    def test_date_only_preserves_deadline_day(self):
        self.assertEqual(collect.date('11/23/2026'),'2026-11-23T23:59:59-05:00')
    def test_eastern_deadline(self):
        self.assertEqual(collect.date('11/02/2028 3:00PM EDT'),'2028-11-02T15:00:00-04:00')
    def test_detail_failure_is_review(self):
        x=self.item('Unspecified opportunity');x['detail_status']='not read'
        self.assertEqual(collect.classify(x)['fit'],'Needs review')
    def test_cancelled_notice_not_open(self):
        x=self.item('Bid cancellation: Food assistance');x['source']='NYC'
        self.assertEqual(collect.classify(x)['availability'],'Closed')
    def test_city_purchase_ranks_low_but_is_retained(self):
        x=self.item('Fleet equipment');x.update(source='NYC',procurement_category='Goods')
        self.assertEqual(collect.classify(x)['fit'],'Unlikely fit')
    def test_partial_city_is_not_success(self):
        with patch.object(collect,'city_complete',side_effect=RuntimeError()),patch.object(collect,'city_record',return_value=([],201)):
            self.assertEqual(collect.city()[1]['state'],'partial')

if __name__=='__main__':unittest.main()
