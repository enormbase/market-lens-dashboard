#!/usr/bin/env python3
"""Offline regression checks. Synthetic notices are only fixtures; never operational data."""
import copy, datetime as dt, json, unittest, tempfile
from pathlib import Path
import update_pboc_7day as u
import audit_marketlens_v4171 as audit

LIVE=json.loads(u.DATA_PATH.read_text())
SEED=copy.deepcopy(LIVE)
SEED['latest_checked_notice']=copy.deepcopy(u.ARCHIVE_HEAD)
# Keep only immutable archive volumes for the historical fixture.
SEED['post_reform_volume_only']=SEED['post_reform_volume_only'][:1]
TODAY=dt.date(2026,12,17)
ANCHOR=u.ARCHIVE_HEAD['source_url']
NEW=u.ROOT+'2026121709000012345/index.html'

def article(date,num,prose,table=True):
    rows=[['期限','操作利率','中标量'],['隔夜','1.25%','535亿元']]
    return (f'<h1>公开市场业务交易公告 [{date[:4]}]第{num}号</h1><div>文章来源：中国人民银行 {date} 09:00:00</div><p>{prose}</p>' + ('<p>隔夜逆回购操作情况</p><table>'+''.join('<tr>'+''.join(f'<td>{x}</td>' for x in row)+'</tr>' for row in rows)+'</table>' if table else '')).encode()

def listing(pairs):
    return ('<h1>中国人民银行</h1>'+''.join(f'<a href="{url}">公开市场业务交易公告 [{y}]第{n}号</a>' for url,(y,n) in pairs)+f'<p>总记录数：{len(pairs)} 当前页：1/1</p>').encode()

def fixture(new=None,new_number=245,fail=False,missing_anchor=False,head_changes=False):
    pairs=([(NEW,(2026,new_number))] if new is not None else [])+([] if missing_anchor else [(ANCHOR,(2026,244))])
    calls=[]
    def f(url):
        calls.append(url)
        if url==u.ROOT+'index.html':
            if head_changes and calls.count(url)>1:return listing([(ANCHOR,(2026,244))])
            return listing(pairs)
        if url==ANCHOR:return article('2026-12-16',244,'2026年12月16日中国人民银行开展了535亿元隔夜逆回购操作。')
        if url==NEW:
            if fail:raise RuntimeError('simulated network failure')
            return new
        raise AssertionError(url)
    return f,calls

class Test(unittest.TestCase):
    def test_live_saved_data(self):
        today=dt.date.today()
        self.assertIs(u.validate(LIVE,today),LIVE)
    def test_seed(self): self.assertIs(u.validate(SEED,TODAY),SEED)
    def invalid(self,mut):
        data=copy.deepcopy(SEED);mut(data)
        with self.assertRaises((ValueError,KeyError,TypeError)):u.validate(data,TODAY)
    def test_delete_point(self):self.invalid(lambda x:x['points'].pop(12))
    def test_change_value(self):self.invalid(lambda x:x['points'][10].update(value=2))
    def test_change_url(self):self.invalid(lambda x:x['points'][10].update(source_url='https://example.com/'))
    def test_fake_post_reform_rate(self):self.invalid(lambda x:x['points'][-1].update(date='2026-11-02'))
    def test_asof_must_not_advance(self):self.invalid(lambda x:x.update(as_of='2026-12-17'))
    def test_volume_not_rate(self):self.invalid(lambda x:x['post_reform_volume_only'][0].update(value=1.4))
    def test_archive_head_unchanged(self):self.invalid(lambda x:x['latest_checked_notice'].update(publication_date='2026-12-17'))
    def test_no_new(self):
        f,c=fixture();self.assertEqual(u.collect(SEED,f,TODAY),SEED);self.assertEqual(c,[u.ROOT+'index.html',ANCHOR,u.ROOT+'index.html'])
    def test_new_overnight(self):
        f,c=fixture(article('2026-12-17',245,'2026年12月17日中国人民银行开展了535亿元隔夜逆回购操作。'))
        d=u.collect(SEED,f,TODAY);self.assertEqual(d['latest_checked_notice']['announcement'],'2026-245');self.assertEqual(d['points'],SEED['points']);self.assertEqual(d['post_reform_volume_only'],SEED['post_reform_volume_only']);self.assertEqual(c.count(NEW),1)
    def test_new_volume(self):
        f,c=fixture(article('2026-12-17',245,'2026年12月17日中国人民银行以固定数量、利率招标、多重价位中标方式开展了3000亿元7天期逆回购操作。'))
        d=u.collect(SEED,f,TODAY);self.assertEqual(d['points'],SEED['points']);self.assertEqual(d['post_reform_volume_only'][-1]['volume_100m_cny'],3000);self.assertNotIn('value',d['post_reform_volume_only'][-1]);self.assertEqual(d['as_of'],'2026-10-30')
        bad=copy.deepcopy(d);bad['post_reform_volume_only'].pop();self.assertRaises(ValueError,u.preserve,d,bad)
    def test_fail_closed_new_rate(self):
        raw=article('2026-12-17',245,'2026年12月17日中国人民银行开展了535亿元7天期逆回购操作。',False)+b''
        raw+= '<p>7天期逆回购操作情况</p><table><tr><td>期限</td><td>中标量</td><td>中标利率</td></tr><tr><td>7天</td><td>535亿元</td><td>1.4%</td></tr></table>'.encode()
        f,_=fixture(raw);self.assertRaises(ValueError,u.collect,SEED,f,TODAY)
    def test_network_failure(self):
        f,_=fixture(b'failure',fail=True);before=copy.deepcopy(SEED);self.assertRaises(RuntimeError,u.collect,SEED,f,TODAY);self.assertEqual(SEED,before)
    def test_missing_anchor(self):
        f,_=fixture(b'irrelevant',missing_anchor=True);self.assertRaises(ValueError,u.collect,SEED,f,TODAY)
    def test_gap(self):
        f,_=fixture(b'irrelevant',new_number=246);self.assertRaises(ValueError,u.collect,SEED,f,TODAY)
    def test_snapshot_change(self):
        f,_=fixture(article('2026-12-17',245,'2026年12月17日中国人民银行开展了535亿元隔夜逆回购操作。'),head_changes=True);self.assertRaises(ValueError,u.collect,SEED,f,TODAY)
    def test_stale_notice(self):
        f,_=fixture();self.assertRaises(ValueError,u.collect,SEED,f,dt.date(2026,12,25))
    def test_archive_audit_no_stale_rate_warning(self):
        today=dt.date.fromisoformat(LIVE['latest_checked_notice']['publication_date']);res=audit.check_file(u.DATA_PATH,today,7,u.DATA_PATH.parent);self.assertFalse(res['errors']);self.assertFalse(res['warnings']);self.assertTrue(res['covered'])
    def test_rollback_audit(self):
        f,_=fixture(article('2026-12-17',245,'2026年12月17日中国人民银行开展了535亿元隔夜逆回购操作。'));d=u.collect(SEED,f,TODAY);self.assertRaises(ValueError,u.preserve,d,SEED)

if __name__=='__main__':unittest.main(verbosity=2)
