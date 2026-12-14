"""Re-quantize an F16 GGUF (e.g. Docker Hub ai/qwen3-reranker:0.6B) to Q8_0 with gguf-py.

Usage: python quantize_q8.py in-f16.gguf out-q8_0.gguf   (needs: pip install gguf numpy)
On a normal network just download ggml-org/Qwen3-Reranker-0.6B-Q8_0-GGUF instead.
"""
import sys, numpy as np
from gguf import GGUFReader, GGUFWriter, GGUFValueType, GGMLQuantizationType as Q
from gguf.quants import quantize
src, dst = sys.argv[1], sys.argv[2]
r = GGUFReader(src)
arch = r.fields['general.architecture'].contents()
w = GGUFWriter(dst, arch)
for k, f in r.fields.items():
    if k.startswith('GGUF.') or k == 'general.architecture': continue
    if k == 'general.file_type':
        w.add_uint32(k, 7); continue  # MOSTLY_Q8_0
    vt = f.types[0]
    val = f.contents()
    if vt == GGUFValueType.ARRAY:
        w.add_key_value(k, val, vt, sub_type=f.types[-1])
    else:
        w.add_key_value(k, val, vt)
for t in r.tensors:
    data = np.array(t.data)
    shape = [int(x) for x in reversed(t.shape)]  # numpy order
    if t.tensor_type == Q.F16 and len(shape) == 2 and shape[-1] % 32 == 0:
        arr = data.reshape(shape).astype(np.float32)
        qd = quantize(arr, Q.Q8_0)
        w.add_tensor(t.name, qd, raw_shape=qd.shape, raw_dtype=Q.Q8_0)
    else:
        w.add_tensor(t.name, data.reshape(shape) if t.tensor_type in (Q.F16, Q.F32) else data, raw_dtype=t.tensor_type)
w.write_header_to_file(); w.write_kv_data_to_file(); w.write_tensors_to_file(); w.close()
