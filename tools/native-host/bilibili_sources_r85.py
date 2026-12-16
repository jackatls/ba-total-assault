"""Snapshot P1 provenance from Bilibili's public video data, over a direct connection."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess

from boss_routes_r85 import HERE,read
from record_cost_axis_r85 import CUES

ARCHIVE=HERE/'evidence/r85-sources.json'
# Deliberately narrow extraction of the selected lines of the three public descriptions.
# A changed description or ambiguous match requires review before replacing the snapshot.
DETAIL={
    'BV17GyWBBEb4':[(r'二队[：:]\s*(\d+\.\d+)C[：:]偶玛','10105'),
                    (r'偶玛\s*(\d+\.\d+)C[：:]水白\s*9\.9C[：:]皋月','20027'),
                    (r'水白\s*(\d+\.\d+)C[：:]皋月[+＋]明日奈[+＋]樱子','20040')],
    'BV1NqYQzRETc':[(r'(\d+)c\s*真纪\s*----1柱','10007')],
    'BV1MQSvBuEKJ':[(r'(\d+)水白[(（]3:34','20027')],
}
P1={'BV1k4AczeEoG':(1,163),'BV1CryczuECT':(4,343)}


def gather(movies):
    rows={}
    for bv in (*DETAIL,*P1):
        raw=subprocess.check_output(['curl.exe','--noproxy','*','--max-time','15','--fail','-sS',
                                     'https://api.bilibili.com/x/web-interface/view?bvid='+bv])
        data=json.loads(raw)['data']
        first=data['pages'][0]
        assert data['bvid']==bv and first['page']==1
        desc=data['desc']
        row=dict(page=1,cid=first['cid'],seconds=first['duration'],
                 desc_sha256=hashlib.sha256(desc.encode('utf8')).hexdigest())
        if bv in DETAIL:
            row.update(source='description',cues=[])
            for pattern,actor in DETAIL[bv]:
                hits=list(re.finditer(pattern,desc))
                assert len(hits)==1,(bv,pattern,len(hits))
                row['cues'].append([actor,float(hits[0].group(1))])
        else:
            movie=read(movies)[bv]
            i,frame=P1[bv]
            event=movie['events'][i]
            assert event['start']==frame
            row.update(source='machine_reading',frame=frame,video_sha256=movie['sha256'],
                       battle_time=event['battle_time'],cues=[[str(event['role_id']),event['cost']]])
        rows[bv]=row
    return rows


def verify(rows):
    assert set(rows)==set(DETAIL)|set(P1)
    for label,cues,_ in CUES.values():
        bv=label.split('-')[0]
        row=rows[bv]
        assert row['page']==1 and row['cid']>0 and row['seconds']>0
        assert len(bytes.fromhex(row['desc_sha256']))==32
        assert row['cues']==[list(c) for c in cues]
        assert row['source']==('description' if bv in DETAIL else 'machine_reading')
        if bv in P1: assert row['frame']==P1[bv][1] and len(bytes.fromhex(row['video_sha256']))==32


if __name__=='__main__':
    if not __debug__: raise RuntimeError('Assertions required')
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--movies',type=Path,help='Fetch public descriptions and check local movie detections')
    p.add_argument('--write',type=Path)
    args=p.parse_args()
    rows=gather(args.movies) if args.movies else read(ARCHIVE)
    verify(rows)
    if args.write:
        assert args.movies
        args.write.write_bytes((json.dumps(rows,indent=1)+'\n').encode())
    print('Verified',len(rows),'source records')
