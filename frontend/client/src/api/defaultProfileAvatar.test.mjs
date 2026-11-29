import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import ts from 'typescript';

// Use the real mappers, substituting only Vite asset imports in Node.
const fallback = '/assets/default-profile-avatar.svg';
const bannerFallback = '/assets/default-profile-banner.svg';
let source = readFileSync(new URL('./mappers.ts', import.meta.url), 'utf8');
source = source.replace("import placeholderCover from '../assets/track-cover-placeholder.svg';", "const placeholderCover = '/assets/track-cover-placeholder.svg';");
source = source.replace("import defaultProfileAvatar from '../assets/default-profile-avatar.svg';", `const defaultProfileAvatar = ${JSON.stringify(fallback)};`);
source = source.replace("import defaultProfileBanner from '../assets/default-profile-banner.svg';", `const defaultProfileBanner = ${JSON.stringify(bannerFallback)};`);
source = source.replace("import { classifyLicenseRecord } from './licenseRecord';", "const classifyLicenseRecord = () => { throw new Error('Not used in avatar tests'); };");
const { outputText } = ts.transpileModule(source, { compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 } });
const { mapUser, mapTrack, mapComentario, profileAvatarUrl, profileBannerUrl } = await import('data:text/javascript;base64,' + Buffer.from(outputText).toString('base64'));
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
