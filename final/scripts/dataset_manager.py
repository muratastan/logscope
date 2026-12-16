"""Check local source availability; download Y only on explicit command. Never execute archive content."""
from pathlib import Path
import argparse,hashlib,json,urllib.request,zipfile,shutil,tarfile
ROOT=Path(__file__).resolve().parents[1]/'datasets'/'harici'
Y_URL='https://zenodo.org/api/records/20001206/files/organization-y.zip/content'
Y_MD5='b1925ff7f043c391d501cfd404e0df10'
X_MD5='b4bf79effa6f3ee1b9e53f278d916620'
BIBLIO='https://idus.us.es/items/53034f60-d215-44b0-a198-eb8a5229218e'
def md5(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'md5').hexdigest()
def check():
    for name,expected in [('organization-x.zip',X_MD5),('organization-y.zip',Y_MD5),('Biblio-US17.tar.gz',None)]:
        p=ROOT/name
        if not p.is_file():print(name,'MISSING');continue
        print(name,p.stat().st_size,'bytes',('MD5 OK' if md5(p)==expected else 'MD5 DIFFERENT') if expected else 'local file; source hash not supplied')
def download_y():
    ROOT.mkdir(parents=True,exist_ok=True);dest=ROOT/'organization-y.zip';part=dest.with_suffix('.zip.part')
    if dest.is_file() and md5(dest)==Y_MD5:print('Already verified:',dest);return
    # Atomic replacement after source checksum verification. No silent partial success.
    with urllib.request.urlopen(Y_URL,timeout=300) as r,part.open('wb') as f:shutil.copyfileobj(r,f,length=1024*1024)
    if md5(part)!=Y_MD5:raise ValueError('Organization Y checksum mismatch; .part retained, not accepted')
    part.replace(dest);print('Verified:',dest)
def inspect_y():
    p=ROOT/'organization-y.zip'
    if md5(p)!=Y_MD5:raise ValueError('Unexpected archive hash')
    with zipfile.ZipFile(p) as z:
        members=[{'name':i.filename,'bytes':i.file_size} for i in z.infolist() if not i.is_dir()]
    out=ROOT/'organization-y-inventory.json';out.write_text(json.dumps({'archive_md5':Y_MD5,'members':members,'warning':'Inventory only. Y log format and rule adaptation must be validated before evaluation.'},indent=2),encoding='utf-8');print(out)
def main():
    p=argparse.ArgumentParser();p.add_argument('action',choices=['check','download-y','inspect-y','biblio-source']);a=p.parse_args()
    if a.action=='check':check()
    elif a.action=='download-y':download_y()
    elif a.action=='inspect-y':inspect_y()
    else:print(BIBLIO,'\nDownload original archive if authorized; save as',ROOT/'Biblio-US17.tar.gz')
if __name__=='__main__':main()
