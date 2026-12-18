'use strict';
document.addEventListener('submit',event=>{
  const form=event.target;
  if(form.method.toLowerCase()!=='post')return;
  const button=event.submitter;
  if(button?.dataset.confirm&&!window.confirm(button.dataset.confirm)){
    event.preventDefault();return;
  }
  // Prevent accidental duplicate submissions, but restore on back navigation.
  if(form.dataset.submitted==='yes'){event.preventDefault();return;}
  form.dataset.submitted='yes';
  if(button){button.setAttribute('aria-busy','true');}
});
window.addEventListener('pageshow',()=>{
  document.querySelectorAll('form[data-submitted]').forEach(form=>delete form.dataset.submitted);
  document.querySelectorAll('button[aria-busy]').forEach(button=>button.removeAttribute('aria-busy'));
});
