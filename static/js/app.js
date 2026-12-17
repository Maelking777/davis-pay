document.querySelectorAll('input[name="amount"]').forEach(el=>el.addEventListener('blur',()=>{if(el.value) el.value=el.value.replace(/[^\d,\.]/g,'')}));
