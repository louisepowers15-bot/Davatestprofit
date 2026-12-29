import unittest
import market_models

class MarketModelTests(unittest.TestCase):
    def setUp(self):
        self.history=[]
        for i in range(12):
            self.history.append({
                'date':f'2025-{(i//28)+1:02d}-{(i%28)+1:02d}', 'league':'Test League',
                'home_name':'Home FC','away_name':'Away FC','home_score':2 if i%2 else 1,'away_score':1,
                'corners_home':6,'corners_away':4,'yellow_cards_home':2,'yellow_cards_away':2,
                'red_cards_home':0,'red_cards_away':0,
            })
    def test_independent_corner_and_card_markets_available_with_data(self):
        match={'league':'Test League','kickoff_iso':'2026-01-01T15:00Z','home':{'name':'Home FC'},'away':{'name':'Away FC'}}
        model=market_models.build_market_model(match,self.history)
        self.assertTrue(model['data_coverage']['corners_available'])
        self.assertTrue(model['data_coverage']['cards_available'])
        self.assertIsNotNone(model['expected_corners'])
        self.assertIsNotNone(model['expected_cards'])
    def test_missing_card_and_corner_data_is_not_fabricated(self):
        history=[{k:v for k,v in row.items() if not any(x in k for x in ('corners','yellow_cards','red_cards'))} for row in self.history]
        match={'league':'Test League','kickoff_iso':'2026-01-01T15:00Z','home':{'name':'Home FC'},'away':{'name':'Away FC'}}
        model=market_models.build_market_model(match,history)
        self.assertFalse(model['data_coverage']['corners_available'])
        self.assertFalse(model['data_coverage']['cards_available'])
        self.assertFalse(any(x['market'] in ('Total corners','Total cards') for x in model['markets']))
    def test_future_matches_are_excluded(self):
        match={'league':'Test League','kickoff_iso':'2025-01-05T15:00Z','home':{'name':'Home FC'},'away':{'name':'Away FC'}}
        model=market_models.build_market_model(match,self.history)
        self.assertEqual(model['data_coverage']['league_matches'],4)
    def test_one_x_two_probabilities_are_a_valid_distribution(self):
        match={'league':'Test League','kickoff_iso':'2026-01-01T15:00Z','home':{'name':'Home FC'},'away':{'name':'Away FC'}}
        model=market_models.build_market_model(match,self.history)
        result=[x['probability'] for x in model['markets'] if x['market']=='Match result']
        self.assertEqual(len(result),3)
        self.assertAlmostEqual(sum(result),1.0,places=2)

    def test_safer_builder_has_higher_threshold(self):
        model={'markets':[{'market':'Total goals','selection':'X','probability':.60,'probability_pct':60},{'market':'BTTS','selection':'Y','probability':.70,'probability_pct':70}]}
        b=market_models.build_bet_builders(model)
        self.assertEqual(len(b['full']),2)
        self.assertEqual(len(b['safer']),1)
        self.assertEqual(b['safer'][0]['selection'],'Y')

if __name__=='__main__': unittest.main()
