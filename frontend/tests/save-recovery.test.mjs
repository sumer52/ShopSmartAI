import { test } from 'node:test';
import assert from 'node:assert/strict';
import {rollbackSavedMembership,toggleSaved} from '../shopping-ui.js';
test('failed bookmark changes restore only affected product, preserving other successes',()=>{
 const a={id:'a'},b={id:'b'},c={id:'c'};
 const initial=[a];const optimistic=toggleSaved(initial,b);const newer=toggleSaved(optimistic,c);
 assert.deepEqual(rollbackSavedMembership(newer,initial,'b'),[c,a]);
 const removing=toggleSaved(newer,a);const withOther=toggleSaved(removing,b);
 assert.deepEqual(rollbackSavedMembership(withOther,newer,'a'),[c,a]);
});
