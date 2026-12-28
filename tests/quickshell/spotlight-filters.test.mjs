import assert from 'node:assert/strict';
import test from 'node:test';
import { parseFileQuery, filterSuggestionEntries } from '../../quickshell/logic/spotlight-filters.mjs';
import { detectIntent } from '../../quickshell/logic/spotlight-intent.mjs';
import { createSearchDispatcher, rankResults, emptyHistory } from '../../quickshell/logic/spotlight-dispatch.mjs';
import { createFilterProvider, createAssistantDraftProvider, createFilesProvider } from '../../quickshell/logic/spotlight-providers.mjs';

test('combined filters, quoted strings, negated terms and aliases', () => {
    assert.deepEqual(parseFileQuery('type:PDF name:"summer trip" -draft folder:"My Downloads" extension:.PDF,txt size:>=1MiB').filters, [
        {key:'kind',value:'pdf',negate:false}, {key:'name',value:'summer trip',negate:false},
        {key:'term',value:'draft',negate:true}, {key:'in',value:'My Downloads',negate:false},
        {key:'ext',value:['pdf','txt'],negate:false}, {key:'size',value:{op:'>=',bytes:1048576},negate:false},
    ]);
    assert.deepEqual(parseFileQuery('foo "bar baz" -name:old').filters, [
      {key:'term',value:'foo',negate:false}, {key:'term',value:'bar baz',negate:false}, {key:'name',value:'old',negate:true}
    ]);
});
test('date filters follow local calendar boundaries, including week and inclusive ranges', () => {
    const now = new Date(2026, 11, 28, 12);
    const ms = (d) => new Date(2026, 11, d).getTime();
    for (const [q, value] of [
        ['modified:today',{min:ms(28),max:ms(29)}], ['modified:yesterday',{min:ms(27),max:ms(28)}],
        ['modified:week',{min:ms(22),max:ms(29)}], ['date:2026-12-01..2026-12-04',{min:ms(1),max:ms(5)}],
        ['before:2026-12-25',{max:ms(25)}], ['after:2026-12-25',{min:ms(25)}]
    ]) assert.deepEqual(parseFileQuery(q, now).filters[0].value, value, q);
});
test('malformed explicit queries stay local; special modes and absolute paths retain precedence', () => {
    for (const q of ['kind:', 'kind:alien', 'size:>wat', 'in:/etc', 'in:../', 'in:.ssh', 'modified:2026-02-31', 'name:"bad', 'unknown:foo', 'ext:png,,jpg']) {
      assert.equal(parseFileQuery(q).ok, false, q); assert.equal(detectIntent(q).mode, 'filter', q);
    }
    for (const q of ['https://example.org','~/Pictures/a.png','/home/max/foo','4-2','Firefox']) assert.equal(detectIntent(q).mode,'all',q);
    assert.equal(detectIntent('? kind:pdf').mode,'web');
    assert.equal(detectIntent('ask: kind:pdf').mode,'assistant');
    assert.equal(detectIntent('/').mode,'filter');
});
test('contextual guide preserves previous valid filter, and offers only explicit actions', async () => {
    const options = filterSuggestionEntries('in:Downloads kind:');
    assert.ok(options.some(item => item.query === 'in:Downloads kind:pdf'));
    assert.equal(filterSuggestionEntries('/ size')[0].example,'size:>100MB');
    const rows = await createFilterProvider().search('/');
    assert.ok(rows.some(item=>item.actions[0].data.query === 'ask: '));
});
test('explicit local search invokes no web, source, app or assistant provider and rejects stale files', async () => {
    const calls = [];
    const others = ['web','source','app','assistant'].map(category=>({category,matches:()=>true,search:()=>{calls.push(category);return Promise.resolve([]);}}));
    const file = {path:'/home/test/Pictures/actual.pdf',name:'actual.pdf',folder:'~/Pictures',size:200,modified:1,score:10};
    const files = createFilesProvider([file], 'kind:pdf');
    const dispatcher = createSearchDispatcher([files,createFilterProvider(),...others]);
    assert.deepEqual((await dispatcher.query('kind:pdf')).map(x=>x.title),['actual.pdf']);
    assert.deepEqual(await dispatcher.query('kind:image'),[]);
    assert.ok((await dispatcher.query('kind:')).every(x=>x.category==='filter'));
    assert.deepEqual(calls,[]);
});
test('assistant entry is optional and an unsent local draft action ranked last', async () => {
    const enabled = createAssistantDraftProvider(true);
    assert.equal((await enabled.search('kind:pdf')).length,0);
    assert.equal((await createAssistantDraftProvider(false).search('ask: hi')).length,0);
    const row = (await enabled.search('ask: What is my battery status?'))[0];
    assert.equal(row.actions[0].id,'ask-draft');
    assert.equal(row.actions[0].data.text,'What is my battery status?');
    assert.equal((await enabled.search('ask:'))[0].actions[0].id,'fill-ask');
    const web = {id:'web',category:'web',score:-100};
    assert.equal(rankResults([row,web],emptyHistory(),false).at(-1).category,'assistant');
});
