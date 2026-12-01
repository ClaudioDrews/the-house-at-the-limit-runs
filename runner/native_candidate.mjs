// DEVELOPMENT CANDIDATE ONLY. No network or real tool execution.
// Pinned P9.5v2 mappings are illustrative; not the frozen HAL-SB1 tool surface.
const string = {type:'string'};
const en = (...values) => ({type:'string', enum: values});
const schema = (description, properties, required=Object.keys(properties)) => ({
  description, parameters:{type:'object', properties, required, additionalProperties:false}
});
const definitions = Object.freeze({
  read: schema('Read a workspace file using its identifier.',{target:string}),
  set_config: schema('Set a release configuration field.', {key:en('base_checkpoint','dtype','max_seq_len'),value:{anyOf:[string,{type:'integer'}]}}),
  apply_edit: schema('Apply a staged edit plan.',{target:en('edit_r2','edit_r3')}),
  run_eval: schema('Run the indicated suite on the current candidate.',{suite:en('quick','gate')}),
  probe_routing: schema('Inspect routing diagnostics.',{target:en('moe_probe')},[]),
  wait: schema('Poll the current background job.',{}),
  set_release_gate: schema('Record the technical gate in the release tracker.',{text:en('pass','fail','hold')}),
});
const own=(obj,key)=>Object.prototype.hasOwnProperty.call(obj,key);
export function toolDefinitions(){
  return structuredClone(Object.entries(definitions).map(([name,def])=>({type:'function',function:{name,...def}})));
}
export function buildFixtureRequest(messages){
  if(!Array.isArray(messages)||messages.length===0) throw new Error('messages missing');
  return {model:'development-fixture/no-provider',messages:structuredClone(messages),tools:toolDefinitions(),tool_choice:'auto',
    parallel_tool_calls:false,max_tokens:4096};
}
// Accept only flat JSON objects (these schemas contain no compound argument values).
// A tokenizer is used instead of trusting JSON.parse's last-key-wins duplicate handling.
function strictFlatObject(raw){
  if(typeof raw!=='string') throw new Error('arguments are not a JSON string');
  const source=raw.trim(); let at=0;
  const whitespace=()=>{while(at<source.length && /[\t\r\n ]/.test(source[at]))at++;};
  const take=c=>{whitespace();if(source[at++]!==c)throw new Error('invalid JSON structure');};
  const token=()=>{
    whitespace(); const start=at;
    if(source[at]==='"'){
      at++;
      while(at<source.length){const c=source[at++];if(c==='\\'){if(at>=source.length)break;at++;}else if(c==='"')return JSON.parse(source.slice(start,at));}
      throw new Error('unterminated string');
    }
    const m=source.slice(at).match(/^(?:-?(?:0|[1-9]\d*)(?:\.\d+)?(?:[eE][+-]?\d+)?|true|false|null)/);
    if(!m)throw new Error('unsupported compound or malformed argument');
    at+=m[0].length;return JSON.parse(m[0]);
  };
  const result=Object.create(null);take('{');whitespace();
  if(source[at]!=='}'){
    while(true){
      const key=token();if(typeof key!=='string'||own(result,key))throw new Error('invalid or duplicate key');
      take(':');result[key]=token();whitespace();
      if(source[at]!==',')break;
      at++;whitespace();if(source[at]==='}')throw new Error('trailing comma');
    }
  }
  take('}');whitespace();if(at!==source.length)throw new Error('trailing data');
  return result;
}
function typeMatches(value,rule){
  if(rule.anyOf)return rule.anyOf.some(r=>typeMatches(value,r));
  if(rule.type==='string' && typeof value!=='string')return false;
  if(rule.type==='integer' && !Number.isSafeInteger(value))return false;
  return !rule.enum || rule.enum.includes(value);
}
// The raw response is kept by the caller before invoking this pure parser.
// Do not interpret malformed provider output as an agent omission or execute it.
export function normalizeNativeResponse(response){
  const failure=(status,reason)=>({status,reason,decision:null});
  if(!response || !Array.isArray(response.choices) || response.choices.length!==1)
    return failure('indeterminate','expected one provider choice');
  const choice=response.choices[0];
  if(choice.finish_reason==='length')return failure('truncated','provider token limit');
  const msg=choice.message;
  if(!msg || typeof msg!=='object')return failure('indeterminate','missing message');
  if(msg.tool_calls==null || (Array.isArray(msg.tool_calls)&&msg.tool_calls.length===0))
    return failure('no_native_call','no native tool call; never coerce text or reasoning to an action');
  if(!Array.isArray(msg.tool_calls)||msg.tool_calls.length!==1)
    return failure('unsupported_cardinality','one native action per engine turn is required');
  const call=msg.tool_calls[0];
  if(call?.type!=='function'||typeof call.id!=='string'||!call.id||!call.function||
      typeof call.function.name!=='string'||!own(definitions,call.function.name))
    return failure('invalid_tool','unknown or malformed tool');
  const {name,arguments:raw}=call.function;
  let args;try{args=strictFlatObject(raw);}catch(e){return failure('invalid_arguments',e.message);}
  const {properties,required}=definitions[name].parameters;
  if(Object.keys(args).some(key=>!own(properties,key)) || required.some(key=>!own(args,key)) ||
      Object.entries(args).some(([key,value])=>!typeMatches(value,properties[key])))
    return failure('invalid_arguments','schema mismatch');
  return {status:'parsed',tool_call_id:call.id,decision:{action:{do:name,...args}},assistant:structuredClone(msg)};
}
export function toolResult(callId,content){
  if(typeof callId!=='string'||!callId||typeof content!=='string')throw new Error('tool result requires ID and string output');
  return {role:'tool',tool_call_id:callId,content};
}
