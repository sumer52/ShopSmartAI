"""Optional offline CLIP visual index. No customer image leaves the server.
Model and index paths are operator-controlled; catalog evidence is rights-checked
again before ranking. Similarity is not confirmation of a product or variant.
"""
import hashlib,io,os,threading
from functools import lru_cache
from pathlib import Path
from PIL import Image,ImageOps

MODEL='clip-vit-base-patch32-onnx'
_slot=threading.BoundedSemaphore(2)

def configured():
    return bool(os.getenv('SHOPSMART_VISUAL_MODEL') and os.getenv('SHOPSMART_VISUAL_INDEX'))

def digest(path):
    with open(path,'rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()

@lru_cache(maxsize=1)
def session(path,stamp):
    import onnxruntime as ort
    # Explicitly disable runtime telemetry before constructing any session.
    ort.disable_telemetry_events()
    so=ort.SessionOptions();so.intra_op_num_threads=2;so.inter_op_num_threads=1
    return ort.InferenceSession(path,sess_options=so,providers=['CPUExecutionProvider'])

def vector(data,model):
    import numpy as np
    with Image.open(io.BytesIO(data)) as im:
        im=ImageOps.exif_transpose(im).convert('RGB')
        im=ImageOps.fit(im,(224,224),method=Image.Resampling.BICUBIC,centering=(.5,.5))
        x=np.asarray(im,dtype=np.float32)/255
    x=(x-np.array([.48145466,.4578275,.40821073],dtype=np.float32))/np.array([.26862954,.26130258,.27577711],dtype=np.float32)
    sess=session(str(model),Path(model).stat().st_mtime_ns)
    v=sess.run(['image_embeds'],{'pixel_values':x.transpose(2,0,1)[None]})[0][0]
    norm=np.linalg.norm(v)
    if v.shape!=(512,) or not np.isfinite(v).all() or norm<=0:raise ValueError('Invalid visual embedding')
    return (v/norm).astype(np.float32)

@lru_cache(maxsize=1)
def load_index(path,stamp,model,model_stamp):
    import numpy as np
    # Refuse oversized index and pickle/object arrays.
    if Path(path).stat().st_size>50_000_000:raise ValueError('Oversized index')
    with np.load(path,allow_pickle=False) as z:
        ids=z['ids'];hashes=z['hashes'];vectors=z['vectors'];model_digest=str(z['model_sha256'].item())
    if model_digest!=digest(model) or len(ids)>10000 or vectors.shape!=(len(ids),512) or len(hashes)!=len(ids) or len(set(ids))!=len(ids) or not np.isfinite(vectors).all() or not np.allclose(np.linalg.norm(vectors,axis=1),1,atol=.001):
        raise ValueError('Invalid or incompatible visual index')
    return ids,hashes,vectors

def similarities(raw,rows):
    """Return per image scores only for a complete current evidence index.
    rows contain (image ID, product ID, descriptor, license, original hash).
    Fall back to legacy descriptor if the operator's index is stale/unavailable.
    """
    if not configured() or not _slot.acquire(blocking=False):return None
    try:
        model=Path(os.environ['SHOPSMART_VISUAL_MODEL']);index=Path(os.environ['SHOPSMART_VISUAL_INDEX'])
        ids,hashes,vectors=load_index(str(index),index.stat().st_mtime_ns,str(model),model.stat().st_mtime_ns)
        lookup={str(i):str(h) for i,h in zip(ids,hashes)}
        if any(lookup.get(r[0])!=r[4] for r in rows):return None
        q=vector(raw,model);scores=vectors@q
        return {str(i):float(s) for i,s in zip(ids,scores)}
    except Exception:return None
    finally:_slot.release()
