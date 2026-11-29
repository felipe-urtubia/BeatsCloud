import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import ts from 'typescript';

// Use the real mappers, substituting only Vite asset imports in Node.
const fallback = '/assets/default-profile-avatar.svg';
const bannerFallback = '/assets/default-profile-banner.svg';
let source = readFileSync(new URL('./mappers.ts', import.meta.url), 'utf8');
source = source.replace("import placeholderCover from '../assets/track-cover-placeholder.svg';", "const placeholderCover = '/assets/track-cover-placeholder.svg';");
for (const [kind, variable] of [['loop','loopCover'],['acapella','acapellaCover'],['drumkit','drumkitCover']]) {
  source = source.replace(`import ${variable} from '../assets/track-cover-${kind}.svg';`, `const ${variable} = '/assets/track-cover-${kind}.svg';`);
}
source = source.replace("import defaultProfileAvatar from '../assets/default-profile-avatar.svg';", `const defaultProfileAvatar = ${JSON.stringify(fallback)};`);
source = source.replace("import defaultProfileBanner from '../assets/default-profile-banner.svg';", `const defaultProfileBanner = ${JSON.stringify(bannerFallback)};`);
source = source.replace("import { classifyLicenseRecord } from './licenseRecord';", "const classifyLicenseRecord = () => { throw new Error('Not used in avatar tests'); };");
const { outputText } = ts.transpileModule(source, { compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 } });
const { mapUser, mapTrack, mapComentario, profileAvatarUrl, profileBannerUrl, defaultTrackCover, resolveTrackCover, isDefaultTrackCover } = await import('data:text/javascript;base64,' + Buffer.from(outputText).toString('base64'));
const base = { id: 42, username: 'avatar_test', first_name: '', last_name: '', email: '', nombre_artistico: 'Avatar test', tipo_usu: 1, foto_perfil: null, foto_fondo: null };
const custom = '/media/profile/test.png';

test('portada local automatica para ambos roles', () => {
  for (const role of [1, 2]) assert.equal(mapUser({...base, tipo_usu: role}).bannerUrl, bannerFallback);
});
test('portada personalizada conserva prioridad', () => {
  assert.equal(mapUser({...base, foto_fondo: custom}).bannerUrl, custom);
  assert.equal(mapUser({...base, foto_fondo: 'https://example.test/banner.png'}).bannerUrl, 'https://example.test/banner.png');
  assert.equal(mapUser({...base, foto_fondo: custom}).avatarUrl, fallback);
});
test('portada ausente vacia o solo espacios usa recurso local', () => {
  for (const value of [undefined, null, '', '  ']) assert.equal(profileBannerUrl(value), bannerFallback);
});

test('avatar local automatico para artista y productor sin foto', () => {
  for (const role of [1, 2]) assert.equal(mapUser({...base, tipo_usu: role}).avatarUrl, fallback);
});
test('foto personalizada tiene prioridad y se actualiza al remapear perfil', () => {
  assert.equal(mapUser(base).avatarUrl, fallback);
  assert.equal(mapUser({...base, foto_perfil: custom}).avatarUrl, custom);
  assert.equal(mapUser({...base, foto_perfil: 'https://example.test/photo.png'}).avatarUrl, 'https://example.test/photo.png');
});
test('foto ausente vacia o solo espacios usa recurso local', () => {
  for (const value of [undefined, null, '', '  ']) assert.equal(profileAvatarUrl(value), fallback);
});
test('tarjeta de pista usa avatar real o predeterminado del productor', () => {
  const track = {id_track:1, nombre_track:'Test', precio:1000, usuario:{...base,tipo_usu:2}, genero:{descripcion:'Pop'}};
  assert.equal(mapTrack(track).producerAvatar, fallback);
  assert.equal(mapTrack({...track,usuario:{...track.usuario,foto_perfil:custom}}).producerAvatar, custom);
});
test('comentarios respetan la foto del autor si esta disponible', () => {
  const comment = {id:1,usuario:base,contenido:'Test',fecha_creacion:'2026-11-28T00:00:00Z'};
  assert.equal(mapComentario(comment).userAvatar, fallback);
  assert.equal(mapComentario({...comment,usuario:{...base,foto_perfil:custom}}).userAvatar, custom);
});

const trackFixture = {id_track:1, nombre_track:'Cover test', precio:1000, usuario:{...base,tipo_usu:2}, genero:{descripcion:'Pop'}};
const trackCovers = {instrumental:'/assets/track-cover-placeholder.svg',loop:'/assets/track-cover-loop.svg',acapella:'/assets/track-cover-acapella.svg',drumkit:'/assets/track-cover-drumkit.svg'};
test('cuatro portadas distintas segun tipo de contenido', () => {
  for (const [kind, expected] of Object.entries(trackCovers)) {
    assert.equal(defaultTrackCover(kind),expected);
    assert.equal(mapTrack({...trackFixture,resource_type:kind,foto:null}).coverUrl,expected);
    assert.ok(isDefaultTrackCover(expected));
  }
  assert.equal(new Set(Object.values(trackCovers)).size,4);
});
test('portada personalizada conserva prioridad para todos los tipos', () => {
  for (const kind of Object.keys(trackCovers)) for (const url of ['/api/track/1/cover/','https://example.test/cover.png']) {
    assert.equal(mapTrack({...trackFixture,resource_type:kind,foto:url}).coverUrl,url);
    assert.equal(resolveTrackCover(url,kind),url);
  }
});
test('foto vacia o ausente y tipo desconocido usan fallback seguro', () => {
  for (const foto of [undefined,null,'','  ']) assert.equal(mapTrack({...trackFixture,resource_type:'loop',foto}).coverUrl,trackCovers.loop);
  for (const kind of [undefined,null,'unknown','constructor','__proto__']) assert.equal(defaultTrackCover(kind),trackCovers.instrumental);
});
test('cambio de categoria actualiza solo una portada predeterminada', () => {
  assert.equal(resolveTrackCover(trackCovers.loop,'acapella'),trackCovers.acapella);
  assert.equal(resolveTrackCover('/media/custom.png','acapella'),'/media/custom.png');
});
