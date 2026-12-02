import test from 'node:test';
import assert from 'node:assert/strict';
import {findAcademicReceipt} from '../src/paypalAcademicReceipts.mjs';

const order='baf25f4a-2bc2-47b9-af66-9d5fc4f1942b';
const reference='PP-TEST-'+order;
const completed='2026-12-02T22:14:03Z';

function purchase(id=10){
  return {
    order_id:order,
    provider:'PAYPAL',
    environment:'TEST',
    status:'TEST_COMPLETED',
    completed_at:completed,
    title:'preview prueba',
    track_id:id,
    amount_clp:21420,
    line_amount_clp:21420,
    amount_minor:2142,
    currency:'USD',
    commercial_entitlements_granted:false,
    download_available:true,
    document:{
      track_id:id,
      amount_clp:21420,
      record_type:'academic_test_receipt',
      verified:true,
      commercial_validity:false,
      license_code:'TEST-'+'A'.repeat(24),
      verification_hash:'a'.repeat(64),
      purchase_reference:reference,
      issue_date:completed
    }
  };
}

function page(rows=[purchase()],number=1,more=false,owner='3'){
  return {
    owner_id:owner,
    environment:'TEST',
    page:number,
    page_size:20,
    has_more:more,
    purchases:rows,
    subscriptions:[]
  };
}

function response(data,status=200){
  return new Response(JSON.stringify(data),{
    status,
    headers:{'content-type':'application/json'}
  });
}

function mocked(data){
  return async()=>response(data);
}

test('comprobante exacto PayPal TEST',async()=>{
  const row=await findAcademicReceipt('3',10,reference,{
    fetchImpl:async(url,options)=>{
      assert.equal(url,
        '/api/payments/paypal/academic/receipts/?page=1');
      assert.equal(options.method,'GET');
      assert.equal(options.credentials,'same-origin');
      assert.equal(options.cache,'no-store');
      assert.equal(options.headers['X-BeatsCloud-Owner'],'3');
      return response(page());
    }
  });

  assert.equal(row.track_id,10);
  assert.equal(row.amount_clp,21420);
  assert.equal(row.amount_minor,2142);
  assert.equal(row.document.commercial_validity,false);
});

test('consulta desde detalle sin referencia previa',async()=>{
  const row=await findAcademicReceipt('3',10,undefined,{
    fetchImpl:mocked(page())
  });
  assert.equal(row.document.purchase_reference,reference);
});

test('rechaza comprobante de otra cuenta',async()=>{
  await assert.rejects(findAcademicReceipt('3',10,reference,{
    fetchImpl:mocked(page([purchase()],1,false,'4'))
  }));
});

test('rechaza pista inexistente',async()=>{
  await assert.rejects(findAcademicReceipt('3',99,undefined,{
    fetchImpl:mocked(page())
  }));
});

test('rechaza referencia de otra orden',async()=>{
  const other='PP-TEST-aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee';

  await assert.rejects(findAcademicReceipt('3',10,other,{
    fetchImpl:mocked(page())
  }));
});

test('rechaza documento con validez comercial',async()=>{
  const row=purchase();
  row.document.commercial_validity=true;

  await assert.rejects(findAcademicReceipt('3',10,reference,{
    fetchImpl:mocked(page([row]))
  }));
});

test('rechaza documento no verificado',async()=>{
  const row=purchase();
  row.document.verified=false;

  await assert.rejects(findAcademicReceipt('3',10,reference,{
    fetchImpl:mocked(page([row]))
  }));
});

test('busqueda correcta entre paginas',async()=>{
  let calls=0;

  const row=await findAcademicReceipt('3',10,reference,{
    fetchImpl:async()=>{
      calls+=1;
      return calls===1
        ? response(page([purchase(11)],1,true))
        : response(page([purchase()],2,false));
    }
  });

  assert.equal(calls,2);
  assert.equal(row.track_id,10);
});

test('rechaza comprobantes ambiguos entre paginas',async()=>{
  let calls=0;

  await assert.rejects(findAcademicReceipt('3',10,reference,{
    fetchImpl:async()=>{
      calls+=1;
      return response(page([purchase()],calls,calls===1));
    }
  }));

  assert.equal(calls,2);
});

test('no acepta una consulta incompleta',async()=>{
  let calls=0;

  await assert.rejects(findAcademicReceipt('3',10,reference,{
    fetchImpl:async()=>{
      calls+=1;
      return calls===1
        ? response(page([purchase()],1,true))
        : response({},503);
    }
  }));
});

test('cancelacion impide iniciar peticion privada',async()=>{
  const controller=new AbortController();
  controller.abort();

  let calls=0;

  await assert.rejects(findAcademicReceipt('3',10,reference,{
    signal:controller.signal,
    fetchImpl:async()=>{
      calls+=1;
      return response(page());
    }
  }),{name:'AbortError'});

  assert.equal(calls,0);
});

test('cancelacion descarta respuesta tardia',async()=>{
  const controller=new AbortController();

  await assert.rejects(findAcademicReceipt('3',10,reference,{
    signal:controller.signal,
    fetchImpl:async()=>{
      controller.abort();
      return response(page());
    }
  }),{name:'AbortError'});
});

test('rechaza identificador de pista invalido',async()=>{
  let calls=0;

  await assert.rejects(findAcademicReceipt('3',0,reference,{
    fetchImpl:async()=>{
      calls+=1;
      return response(page());
    }
  }));

  assert.equal(calls,0);
});
