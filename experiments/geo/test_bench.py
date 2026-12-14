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
