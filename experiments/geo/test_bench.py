import unittest
from bench import outcome, predict, representatives
from compare import agree


class GeoTests(unittest.TestCase):
    def test_limit_and_source_balance(self):
        rows=[dict(title=str(i), source=str(i//2), publishTime=str(i)) for i in range(10)]
        chosen=representatives({'articles':rows})
        self.assertEqual([s for s,_ in chosen],['4','3','2','1'])
        self.assertTrue(chosen[0][1].startswith('9'))

    def test_event_over_speaker(self):
        text='Berlin condemns flooding in Lima\n'
        cities=[('Berlin',0,('Berlin','DE',52,13,'CITY')),('Lima',text.index('Lima'),('Lima','PE',-12,-77,'CITY'))]
        self.assertEqual(predict([('source',text)],{text:cities},'context',{},None)['location'],'Lima')

    def test_conflict(self):
        text='Floods in Rome and in Oslo\n'
        places=[(n,text.index(n),(n,n,1,1,'CITY')) for n in ('Rome','Oslo')]
        self.assertFalse(predict([('source',text)],{text:places},'context',{},None))

    def test_unknown_and_coarse(self):
        place=dict(location='Example',lat=0,lon=0)
        self.assertEqual(outcome(None,place),'spurious')
        self.assertEqual(outcome(dict(lat=3,lon=5,coarseNames=['Example']),place),'coarse')
        self.assertFalse(agree(place,dict(place,lon=4)))

    def test_feature_scope_and_codes(self):
        from bench import country_codes, mordecai_place
        codes = country_codes()
        for feature,scope in [('PPLA2','CITY'), ('PPLC','CITY'), ('PCLI','COUNTRY'), ('ADM1','PLACE'), (None,'PLACE')]:
            entity = dict(name='Example',lat='1',lon='2',country_code3='usa',feature_code=feature)
            self.assertEqual(mordecai_place(entity,codes), ('Example','US',1.,2.,scope))
        self.assertEqual(codes['TUR'],'TR')

    def test_unknown_codes_cannot_support_a_city(self):
        text = 'Oslo Norway\n'
        def score(code):
            places = [('Oslo',0,('Oslo',code,60,10,'CITY')), ('Norway',5,('Norway',code,61,9,'COUNTRY'))]
            return predict([('source',text)],{text:places},'context',{},None)
        self.assertFalse(score(''))
        self.assertEqual(score('NO')['location'],'Oslo')

    def test_repeated_mentions_count_once(self):
        text = 'Flooding in Lima near Lima\n'
        mentions = [('Lima',p,('Lima','PE',-12,-77,'CITY')) for p in (12,22)]
        guess = predict([('A',text)],{text:mentions},'context',{},None)
        self.assertEqual(guess['sources'],1)
        self.assertEqual(guess['margin'],9)

    def test_blind_review(self):
        from audit import sample
        keys = 'abcdef'
        feed = [dict(id=k,articles=[]) for k in keys]
        x = dict(lat=1,lon=2)
        y = dict(lat=2,lon=3)
        a = dict(inputs={},real=dict(zip(keys,[x,x,x,{}, {},{}])))
        b = dict(inputs={},real=dict(zip(keys,[x,y,{},y,{},{}])))
        counts, rows = sample(feed,a,b,1)
        self.assertEqual(len(rows),5)
        self.assertEqual(counts['conflict'],1)
        self.assertEqual(counts['neither'],2)
        self.assertEqual(rows,sample(feed[::-1],a,b,1)[1])
        self.assertTrue(all(set(r)=={'key','articles','decision'} for r in rows))
        with self.assertRaises(ValueError):
            sample(feed,a,dict(b, inputs={'changed':1}),1)
