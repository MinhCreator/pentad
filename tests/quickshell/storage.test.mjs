import test from "node:test";
import assert from "node:assert/strict";
import { actions, prompt, suggestion } from "../../quickshell/logic/storage.mjs";

const data = {
    volumes: [{name:"private", total:900, free:20}],
    processes: [{name:"private"}], snapshots:["private"],
    folders: [{name:"private", size:500}, {name:".config", size:100}],
    caches: [{name:".cache/thumbnails", size:20}],
    destinations: [{path:"/mnt/private", device:"1", free:600}]
};

test("partial scans only offer caches subject to full revalidation", () => {
    assert.deepEqual(actions(null), []);
    assert.deepEqual(actions({...data, partial:true}).map(item => item.action), ["clean"]);
    assert.deepEqual(actions({...data, destinations:[]}).map(item => item.action), ["clean"]);
    assert.deepEqual(actions(data).map(item => item.action), ["clean", "move"]);
});

test("remote prompts omit paths, filenames, processes and snapshot names", () => {
    const choices = actions(data);
    const remote = JSON.stringify(prompt(data, choices, false, "Help"));
    assert.doesNotMatch(remote, /private|thumbnails|mnt/);
    assert.match(remote, /500/);
    assert.match(JSON.stringify(prompt(data, choices, true, "Help")), /thumbnails/);
});

test("model text can only select existing candidates, never provide commands", () => {
    const choices = actions(data);
    assert.equal(suggestion("run a command", choices), null);
    const result = suggestion(JSON.stringify({advice:"Review", ids:[0,1,1,9,"2", {action:"delete"}]}), choices);
    assert.deepEqual(result.rows, [choices[0]]);
});
