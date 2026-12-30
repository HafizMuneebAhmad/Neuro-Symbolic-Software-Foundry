import { useEffect, useRef, useState, type FormEvent } from 'react';
import { createRoot } from 'react-dom/client';
import { BrowserRouter, Link, NavLink, Route, Routes, useNavigate, useParams } from 'react-router-dom';
import { ArrowRight, Check, CheckCircle2, Circle, Copy, FileCode2, FolderOpen, Hexagon, LoaderCircle, Plus, ShieldCheck, XCircle } from 'lucide-react';
import hljs from 'highlight.js/lib/common';
import 'highlight.js/styles/github.css';
import { api, ApiError, type Requirement, type Run } from './api';
import './style.css';
import './readability.css';

const words = (s: string) => s.replaceAll('_',' ').replace(/^./, x => x.toUpperCase());
function CopyButton({value, label='Copy'}: {value:string; label?:string}) {
  const [copied,setCopied] = useState(false);
  const [error,setError] = useState(false);
  return <><button className="quiet" aria-label={label} onClick={async()=>{try {await navigator.clipboard.writeText(value);setCopied(true);setTimeout(()=>setCopied(false),1800);} catch {setError(true);}}}>{copied ? <Check size={15}/> : <Copy size={15}/>} {copied?'Copied':label}</button>{error&&<small role="alert">Clipboard unavailable. Select the text to copy.</small>}</>;
}
function App() {
  const [open,setOpen] = useState(false), [id,setId] = useState('');
  const navigate = useNavigate();
  return <div className="shell"><aside className="sidebar"><Link to="/" className="brand"><Hexagon size={27}/><span>FOUNDRY<small>Neuro-symbolic software</small></span></Link><div className="nav-label">WORKSPACE</div><nav><NavLink to="/" end><Plus size={18}/>New run</NavLink><button onClick={()=>setOpen(!open)}><FolderOpen size={18}/>Open by request ID</button></nav>{open&&<form className="open-form" onSubmit={e=>{e.preventDefault();navigate('/runs/'+encodeURIComponent(id.trim()));setOpen(false);}}><label htmlFor="open-id">Request ID</label><input id="open-id" required value={id} onChange={e=>setId(e.target.value)} placeholder="Paste a request UUID"/><button type="submit">Open run <ArrowRight size={15}/></button></form>}<footer><span className="local-dot"/> LOCAL WORKSPACE<small>Human review stays in your hands.</small></footer></aside><main><Routes><Route path="/" element={<NewRun/>}/><Route path="/runs/:requestId" element={<Workspace/>}/><Route path="*" element={<div className="page"><h1>Page unavailable</h1><Link to="/">Start a new run</Link></div>}/></Routes></main></div>;
}
function NewRun() {
  const navigate=useNavigate();
  const [description,setDescription]=useState(''),[criteria,setCriteria]=useState(''),[constraints,setConstraints]=useState(''),[language,setLanguage]=useState('python');
  const [errors,setErrors]=useState<Record<string,string>>({}),[busy,setBusy]=useState(false),[message,setMessage]=useState('');
  const submission=useRef<Requirement|null>(null), submitting=useRef(false);
  const lines=(value:string)=>value.split('\n').map(x=>x.trim()).filter(Boolean);
  async function submit(event:FormEvent) {
    event.preventDefault(); if(submitting.current)return;
    const issues:Record<string,string>={};
    if(description.trim().length<20)issues.description='Describe the requirement in at least 20 characters.';
    if(!lines(criteria).length)issues.acceptance_criteria='Add at least one acceptance criterion.';
    if(!language.trim())issues.target_language='Enter a target language.';
    setErrors(issues);if(Object.keys(issues).length)return;
    const fields={description:description.trim(),acceptance_criteria:lines(criteria),constraints:lines(constraints),target_language:language.trim()};
    if(!submission.current||JSON.stringify({...submission.current,request_id:undefined})!==JSON.stringify(fields)) submission.current={...fields,request_id:crypto.randomUUID()};
    submitting.current=true;setBusy(true);setMessage('');
    try {const result=await api<{request_id:string}>('/runs',{method:'POST',body:JSON.stringify(submission.current)});navigate('/runs/'+result.request_id);}
    catch(error){if(error instanceof ApiError&&Array.isArray(error.detail)){setErrors(Object.fromEntries(error.detail.map((e:{loc:string[];msg:string})=>[e.loc[1],e.msg])));}else setMessage(error instanceof ApiError?error.message:'Could not reach the API. Retry uses the same request ID.');}
    finally{submitting.current=false;setBusy(false);}
  }
  return <div className="page new-run"><div className="eyebrow">WORKSPACE / NEW RUN</div><h1>What should we build?</h1><p className="lead">Define the requirement. Set the acceptance criteria. Review the result.</p><form onSubmit={submit} noValidate><section className="editor-card"><div className="section-heading"><FileCode2 size={18}/><h2>Coding requirement</h2><span>01</span></div><label className="sr-only" htmlFor="description">Coding requirement</label><textarea id="description" className="requirement" placeholder="Describe the software you need, its expected behavior, and the context it will run in…" value={description} onChange={e=>setDescription(e.target.value)} aria-invalid={!!errors.description} aria-describedby="description-error"/><small className="field-error" id="description-error">{errors.description}</small><div className="editor-foot">Be specific about inputs, outputs, and edge cases.<span>{description.length} characters</span></div></section><section className="form-section"><label htmlFor="criteria">Acceptance criteria <span>Required</span></label><p>One testable outcome per line.</p><textarea id="criteria" rows={4} value={criteria} onChange={e=>setCriteria(e.target.value)} placeholder={'Returns the expected output for valid input\nHandles invalid input with a clear error'} aria-invalid={!!errors.acceptance_criteria}/><small className="field-error">{errors.acceptance_criteria}</small></section><div className="options"><div><label htmlFor="language">Target language</label><input id="language" value={language} onChange={e=>setLanguage(e.target.value)}/><small className="field-error">{errors.target_language}</small></div><div><label htmlFor="constraints">Constraints <span>Optional · one per line</span></label><textarea id="constraints" rows={2} placeholder="Libraries, compatibility, or implementation constraints" value={constraints} onChange={e=>setConstraints(e.target.value)}/></div></div>{message&&<div role="alert" className="notice error">{message}</div>}<div className="submit-row"><span><ShieldCheck size={17}/>Every build pauses for human review.</span><button className="primary" disabled={busy}>{busy?<LoaderCircle className="spin" size={17}/>:<ArrowRight size={17}/>} {busy?'Starting…':'Run Foundry'}</button></div></form></div>;
}
function Workspace() {
  const {requestId=''}=useParams();
  const [run,setRun]=useState<Run|null>(null),[error,setError]=useState(''),[view,setView]=useState('code'),[file,setFile]=useState(''),[reviewing,setReviewing]=useState(false);
  const decisionLock=useRef(false);
  const [decisionBusy,setDecisionBusy]=useState(false);
  const [retryStage,setRetryStage]=useState('');
  useEffect(()=>{let alive=true;let timer:ReturnType<typeof setTimeout>;setRun(null);setError('');setFile('');
    async function load(){try{const next=await api<Run>('/runs/'+encodeURIComponent(requestId));if(!alive)return;setRun(next);setError('');if(next.executing)timer=setTimeout(load,1200);}catch(e){if(alive)setError(e instanceof ApiError?e.message:'Connection to Foundry was lost. Reload to reconnect.');}}
    void load();return()=>{alive=false;clearTimeout(timer);};
  },[requestId,reviewing]);
  async function decide(approved:boolean){if(decisionLock.current)return;decisionLock.current=true;setDecisionBusy(true);
    try{await api('/runs/'+requestId+'/review',{method:'POST',body:JSON.stringify({approved})});setReviewing(x=>!x);}
    catch(e){setError(e instanceof ApiError?e.message:'Could not submit review. Reload the saved request before retrying.');}
    finally{decisionLock.current=false;setDecisionBusy(false);}
  }
  async function resumeRun(){
    if(decisionLock.current)return;
    decisionLock.current=true;setDecisionBusy(true);
    try {await api('/runs/'+requestId+'/resume',{method:'POST'});setReviewing(x=>!x);}
    catch(e){setError(e instanceof ApiError?e.message:'Could not reach the API. Restore the connection and retry Resume run.');}
    finally{decisionLock.current=false;setDecisionBusy(false);}
  }
  async function retryFailed(){
    if(!run||decisionLock.current)return;
    const stage=run.retry_stages.includes(retryStage)?retryStage:run.retry_stages.includes(run.suggested_retry_stage||'')?run.suggested_retry_stage:run.retry_stages.at(-1);
    decisionLock.current=true;setDecisionBusy(true);
    try {await api('/runs/'+requestId+'/retry',{method:'POST',body:JSON.stringify({stage})});setReviewing(x=>!x);}
    catch(e){setError(e instanceof ApiError?e.message:'Retry could not reach the API. Reload the saved request before retrying.');}
    finally{decisionLock.current=false;setDecisionBusy(false);}
  }
  const paths=Object.keys(run?.files||{}),selected=paths.includes(file)?file:paths[0];
  const source=run?.files[selected]||'';
  const language=run?.requirement.target_language||'python';
  const code=hljs.getLanguage(language)?hljs.highlight(source,{language}).value:hljs.highlightAuto(source).value;
  const recordNames:Record<string,string>={architecture:'Architecture',formal_specification:'Specification',verification_reports:'Verification',security_reports:'Security findings',sandbox_reports:'Sandbox results'};
  return <div className="page workspace"><div className="eyebrow">WORKSPACE / RUN</div><header className="run-header"><div><h1>{run?.requirement.description.split('\n')[0]||'Run workspace'}</h1><div className="identity"><code>{requestId}</code><CopyButton value={requestId} label="Copy ID"/></div></div><span className={'status '+(run?.status||'loading')}>{run?.status==='completed'?<CheckCircle2 size={16}/>:run?.status==='failed'?<XCircle size={16}/>:run?.executing?<LoaderCircle size={16} className="spin"/>:<Circle size={16}/>} {run?.status?words(run.status):run?.executing?'Starting':'Loading'}</span></header>{error&&<div className="notice error" role="alert">{error}</div>}{run?.recovery&&<div className="notice" role="status">{run.recovery}{run.can_resume&&<button className="primary resume-button" disabled={decisionBusy} onClick={resumeRun}>{decisionBusy?"Resuming…":"Resume run"}</button>}</div>}{run?.error&&<div className="notice error" role="alert">{run.error}</div>}{run?.errors.map((e,i)=><div className="notice error" key={i}>{e}</div>)}{!run&&!error&&<p role="status">Loading saved request…</p>}{run&&run.retry_stages?.length>0&&<section className="retry-panel"><div><h2>Recover this run</h2><p>Keep this request ID and restart from a saved stage. Later outputs will be regenerated. Model stages may incur API usage.</p></div><div className="retry-controls"><label htmlFor="retry-stage">Restart at</label><select id="retry-stage" disabled={decisionBusy} value={run.retry_stages.includes(retryStage)?retryStage:run.retry_stages.includes(run.suggested_retry_stage||'')?run.suggested_retry_stage!:run.retry_stages.at(-1)} onChange={e=>setRetryStage(e.target.value)}>{run.retry_stages.map(stage=><option key={stage} value={stage}>{words(stage)}</option>)}</select><button className="primary" disabled={decisionBusy} onClick={retryFailed}>{decisionBusy?'Starting retry…':'Retry selected stage'}</button></div></section>}{run&&<div className="run-grid"><aside className="stages"><h2>Workflow</h2><p>Reported by the backend</p><ol>{run.stages.map(stage=><li key={stage} className={run.stage===stage?'current':''}>{run.stage===stage?<Circle size={16} fill="currentColor"/>:run.stage_evidence.includes(stage)?<CheckCircle2 size={16}/>:<Circle size={16}/>}<div>{words(stage)}<small>{run.stage===stage?'Current stage':run.stage_evidence.includes(stage)?'Completed':'No completion recorded'}</small></div></li>)}</ol></aside><section className="outputs"><div className="output-tabs" role="tablist" aria-label="Run outputs"><button role="tab" aria-selected={view==='code'} onClick={()=>setView('code')}>Generated code {paths.length>0&&<span>{paths.length}</span>}</button>{Object.entries(recordNames).filter(([key])=>{const r=run.records[key];return r&&Object.keys(r as object).length>0;}).map(([key,label])=><button role="tab" aria-selected={view===key} key={key} onClick={()=>setView(key)}>{label}</button>)}<button role="tab" aria-selected={view==='requirement'} onClick={()=>setView('requirement')}>Requirement</button></div>{view==='code'?<>{run.artifact_note&&<p className="artifact-note">{run.artifact_note}</p>}{paths.length?<div className="code-layout"><div className="file-tree" aria-label="Generated files"><div className="tree-title">FILES</div>{paths.map(path=><button key={path} className={path===selected?'selected':''} onClick={()=>setFile(path)}><FileCode2 size={15}/><span>{path}</span></button>)}</div><div className="code-pane"><div className="file-header"><code>{selected}</code><CopyButton value={source} label="Copy code"/></div><pre tabIndex={0} aria-label="Generated code"><code className="hljs" dangerouslySetInnerHTML={{__html:code}}/></pre></div></div>:<div className="empty"><FileCode2 size={29}/><h3>No generated files yet</h3><p>{run.executing?'Files will appear as the backend persists output.':'Available specification and reports can be opened above.'}</p></div>}</>:<div className="record-view"><h2>{view==='requirement'?'Requirement':recordNames[view]}</h2><Record value={view==='requirement'?run.requirement:run.records[view]}/></div>}{run.review_pending&&<div className="review"><div><h3>Ready for your review</h3><p>Inspect the generated files and reports before deciding.</p></div><div className="review-actions"><button disabled={decisionBusy} onClick={()=>decide(false)}><XCircle size={16}/>Reject</button><button className="primary" disabled={decisionBusy} onClick={()=>decide(true)}><CheckCircle2 size={16}/>Approve</button></div></div>}{run.executing&&<div className="execution"><LoaderCircle className="spin" size={16}/>Backend executing. Saved output refreshes automatically.</div>}</section></div>}</div>;
}
function Record({value}:{value:unknown}) {
  if(value===null||value===undefined)return <p>No record available.</p>;
  if(typeof value!=='object')return <span className="record-value">{String(value)}</span>;
  if(Array.isArray(value))return <ul className="record-list">{value.map((item,i)=><li key={i}><Record value={item}/></li>)}</ul>;
  return <dl className="record">{Object.entries(value).map(([key,item])=><div key={key}><dt>{words(key)}</dt><dd><Record value={item}/></dd></div>)}</dl>;
}
createRoot(document.getElementById('root')!).render(<BrowserRouter><App/></BrowserRouter>);

