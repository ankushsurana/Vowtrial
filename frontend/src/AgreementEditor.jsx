import React from 'react';

const empty={parties:[],responsibilities:[],deliverables:[],deadlines:[],dependencies:[],conditions:[],evidence:'',confirmation:'unconfirmed',statement_type:'understanding'};

export default function AgreementEditor({value,onChange}){
 const details={...empty,...(value||{})};
 const set=(field,next)=>onChange({...details,[field]:next});
 const lines=(field,label)=> <label key={field}>{label}<textarea rows={2} value={details[field].join('\n')} onChange={e=>set(field,e.target.value.split('\n').map(x=>x.trim()).filter(Boolean))}/></label>;
 return <section className="agreement-details"><h3>Agreement details</h3>
  {lines('parties','People or organizations involved')}
  <h4>Responsibilities</h4>
  {details.responsibilities.map((item,index)=><div className="editor-columns" key={index}>
   <label>Party<input value={item.party} onChange={e=>set('responsibilities',details.responsibilities.map((r,i)=>i===index?{...r,party:e.target.value}:r))}/></label>
   <label>Action<input value={item.action} onChange={e=>set('responsibilities',details.responsibilities.map((r,i)=>i===index?{...r,action:e.target.value}:r))}/></label>
   <label>Deadline as stated<input value={item.deadline||''} onChange={e=>set('responsibilities',details.responsibilities.map((r,i)=>i===index?{...r,deadline:e.target.value}:r))}/></label>
   <button type="button" onClick={()=>set('responsibilities',details.responsibilities.filter((_,i)=>i!==index))}>Remove</button>
  </div>)}
  <button type="button" onClick={()=>set('responsibilities',[...details.responsibilities,{party:'',action:'',deadline:'',confirmed:null}])}>Add responsibility</button>
  {lines('deliverables','Deliverables')}{lines('deadlines','Deadlines as stated')}{lines('dependencies','Dependencies')}{lines('conditions','Conditions')}
  <label>Confirmation status<select value={details.confirmation} onChange={e=>set('confirmation',e.target.value)}>{['unconfirmed','reported_confirmed','tentative','disputed'].map(x=><option key={x} value={x}>{x.replaceAll('_',' ')}</option>)}</select></label>
  <label>Statement type<select value={details.statement_type} onChange={e=>set('statement_type',e.target.value)}>{['agreement','promise','request','expectation','proposal','conditional','understanding','disputed'].map(x=><option key={x}>{x}</option>)}</select></label>
  <label>Evidence or original wording<textarea rows={2} value={details.evidence} onChange={e=>set('evidence',e.target.value)}/></label>
 </section>;
}
