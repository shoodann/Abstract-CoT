"""Check indirect information paths in the repository's mask with an unsaved tiny CPU model."""
import argparse,ast,json,pathlib,torch
from transformers import Qwen3Config,Qwen3ForCausalLM
p=argparse.ArgumentParser();p.add_argument('--root',type=pathlib.Path,default=pathlib.Path('.'));args=p.parse_args();root=args.root.resolve()
tree=ast.parse((root/'abstract_cot_pilot/modeling.py').read_text(encoding='utf-8'))
node=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='attention_bias')
ns={'torch':torch,'PROMPT':0,'COT':1,'BEGIN':2,'ABS':3,'END':4,'ANSWER':5}
exec(compile(ast.Module(body=[node],type_ignores=[]),str(root/'abstract_cot_pilot/modeling.py'),'exec'),ns)
torch.manual_seed(67)
m=Qwen3ForCausalLM(Qwen3Config(vocab_size=100,hidden_size=32,intermediate_size=64,num_hidden_layers=3,num_attention_heads=4,num_key_value_heads=2,head_dim=8,tie_word_embeddings=True)).eval()
segments=[0,0,2,4];bias=ns['attention_bias'](segments,False,torch.device('cpu'),torch.float32,blocked_cols=[0])
with torch.inference_mode():
 a=m.model(torch.tensor([[11,12,13,14]]),attention_mask=bias,output_hidden_states=True,use_cache=False).hidden_states
 b=m.model(torch.tensor([[22,12,13,14]]),attention_mask=bias,output_hidden_states=True,use_cache=False).hidden_states
result={'scope':'Potential architectural path, not proof of its use by the trained checkpoint. No ABS positions present.','seed':67,'segments':segments,'blocked_cols':[0],'first_layer_end_delta':float((a[1][0,-1]-b[1][0,-1]).abs().max()),'final_layer_end_delta':float((a[-1][0,-1]-b[-1][0,-1]).abs().max())}
assert result['first_layer_end_delta']<1e-6
assert result['final_layer_end_delta']>1e-6
(root/'reports/project-xray-20261205/data/mask_probe.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
print(json.dumps(result))
