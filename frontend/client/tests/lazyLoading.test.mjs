import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
const read = name => readFileSync(new URL('../src/' + name, import.meta.url), 'utf8').replace(/\r\n/g, '\n');
const app = read('App.tsx');
const main = read('main.tsx');
const names = ['TrackDetailModal','UploadTrackModal','AuthModal','AccountDeletionModal'];
const lazy = (source, name) => {
  assert.ok(source.includes(`const ${name} = React.lazy(() => import('./components/${name}')`));
  assert.ok(!source.includes(`import { ${name} } from`));
};
test('four closed modals are deferred until first opening', () => {
  names.forEach(name => lazy(app, name));
  assert.match(app,/if \(!open && !activated\) return null/);
  assert.match(app,/if \(open\) setActivated\(true\)/);
  for (const [name,condition] of [[names[0],'selectedTrackId !== null'],[names[1],'uploadModalOpen'],[names[2],'authModalOpen'],[names[3],'accountDeletionOpen']]) {
    assert.ok(app.includes(`<DeferredModal open={${condition}}`));
    assert.ok(app.includes(`<${name}\n`));
  }
});
test('deferred windows preserve close controls and payment processing stays eager', () => {
  assert.match(app,/<React.Suspense fallback=\{open \?/);
  assert.match(app,/onClick=\{onClose\}[^>]*>Cerrar<\/button>/);
  assert.match(app,/import \{ PayPalPendingOrder \} from/);
  assert.match(app,/import \{ SubscriptionFineReturn \} from/);
  assert.match(app,/<PayPalPendingOrder onComplete=\{finishSandbox\}/);
  assert.match(app,/<GlobalAudioPlayer onOpenTrackDetail=\{handleOpenTrackDetail\}/);
});
test('account links retain exact token props and lazy route components', () => {
  ['AccountActivationPage','PasswordResetPage'].forEach(name => lazy(main,name));
  assert.match(main,/<React.Suspense fallback=/);
  assert.match(main,/uidb64=\{activationMatch\[1\]\}/);
  assert.match(main,/token=\{activationMatch\[2\]\}/);
  assert.match(main,/uidb64=\{passwordResetMatch\[1\]\}/);
  assert.match(main,/token=\{passwordResetMatch\[2\]\}/);
});
