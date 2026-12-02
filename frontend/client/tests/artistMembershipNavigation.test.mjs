import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import ts from 'typescript';
const load = async (path) => {
  const code = ts.transpileModule(readFileSync(new URL(path, import.meta.url), 'utf8'), {compilerOptions:{module:ts.ModuleKind.ESNext,target:ts.ScriptTarget.ES2022}}).outputText;
  return import('data:text/javascript;base64,' + Buffer.from(code).toString('base64'));
};
const { readArtistProfileSection: section, makeArtistNavigationUrl: go, artistSidebarTab: active, readPageNavigation } = await load('../src/navigation/urlState.ts');
const { getProtectedSectionNotice: guard } = await load('../src/navigation/authGuard.ts');
const base = 'http://localhost:3000/';
test('membership uses private profile route and preserves unrelated parameters', () => {
  const dest = new URL(go(base+'?tab=catalogo&resource=loop&track=7&profile=other&keep=1','membresias'),base);
  assert.equal(readPageNavigation(dest.search).tab,'perfil'); assert.equal(section(dest.search),'membresias');
  assert.equal(dest.searchParams.get('keep'),'1'); for(const key of ['track','profile','resource']) assert.equal(dest.searchParams.has(key),false);
});
test('library, favorites and catalog remove membership selection', () => {
  for(const tab of ['perfil','favoritos','catalogo']) { const dest=new URL(go(base+'?tab=perfil&profile_section=membresias',tab),base); assert.equal(section(dest.search),'compras'); assert.equal(dest.searchParams.has('profile_section'),false); assert.equal(readPageNavigation(dest.search).tab,tab); }
});
test('direct links and browser history resolve exact private section', () => {
  assert.equal(section('?tab=perfil&profile_section=membresias'),'membresias');
  for(const query of ['?tab=perfil','?tab=perfil&profile_section=membresias&profile=other','?tab=catalogo&profile_section=membresias','?tab=perfil&profile_section=membresias&profile_section=compras']) assert.equal(section(query),'compras');
});
test('sidebar selection is specific to private artist section', () => {
  assert.equal(active('perfil','membresias','artista'),'membresias'); assert.equal(active('perfil','compras','artista'),'perfil'); assert.equal(active('favoritos','membresias','artista'),'favoritos'); assert.equal(active('perfil_externo','membresias','artista'),'perfil_externo'); assert.equal(active('perfil','membresias','productor'),'perfil');
});
test('anonymous and producer accounts cannot access artist membership section', () => {
  assert.equal(guard('membresias',null).requiresLogin,true); assert.equal(guard('membresias','productor').requiresLogin,false); assert.equal(guard('membresias','artista'),null); assert.equal(guard('perfil','productor'),null);
});
