import QtQuick
import QtQml
import qs.theme
import qs.features.settings
import qs.services
import "../logic/config.mjs" as Config
import "../logic/i18n.mjs" as I18n
Rectangle {
    id: scene
    width: 720; height: 900; color: Theme.tokens.surface
    property alias page: store
    property alias config: fakeConfig
    property alias backend: fake
    property var fixtures: [
        {id:"maxxxbond.downloader",kind:"widget",name:"Download",summary:"Download videos, music and pictures from a link",author:"maxxxbond",url:"https://github.com/maxxxbond/pentad-downloader",path:"",commit:"785f51c2449f17e1fdd08969340fa429cd3b2a21",license:"GPL-3.0-only",spotlight:true},
        {id:"pentad.dusk",kind:"theme",name:"Dusk",summary:"Soft violet at dusk",author:"Pentad",url:"https://github.com/maxxxbond/pentad",path:"packages/theme/v1/examples/dusk",commit:"5b60e0aec208e4011fd500df2669d99649f7b56c",license:"GPL-3.0-only",spotlight:false},
        {id:"pentad.daylight",kind:"theme",name:"Daylight",summary:"A clear blue day",author:"Pentad",url:"https://github.com/maxxxbond/pentad",path:"packages/theme/v1/examples/daylight",commit:"5b60e0aec208e4011fd500df2669d99649f7b56c",license:"GPL-3.0-only",spotlight:false}
    ]
    QtObject {
        id: fakeConfig
        property var documents: ({theme:Config.parseDocument('theme', JSON.stringify(Config.defaults.theme)).value, interface:Config.parseDocument('interface',JSON.stringify(Config.defaults.interface)).value})
        property var revisions: ({theme:"A",interface:"B"})
        property var documentStates: ({theme:{kind:"ready"},interface:{kind:"ready"}})
        property var writing: ({})
        property int serial: 0
        property int saves: 0
        property string helperPath: ""
        signal commandFinished(string id, var result)
        function save(name,value,rev,meta) {
            const id = "save-" + (++serial);
            saves++;
            const correct = rev === undefined || rev === revisions[name];
            Qt.callLater(function() {
                if (!correct) { commandFinished(id,{ok:false,reason:"conflict"}); return; }
                documents = Object.assign({},documents,{[name]:value}); revisions = Object.assign({},revisions,{[name]:id});
                commandFinished(id,{ok:true,revision:id});
            });
            return id;
        }
        function intervene() { revisions = Object.assign({}, revisions, {theme:"intervening"}); }
    }
    QtObject {
        id: fakeServices
        property bool preview: false
        property bool safeMode: false
        property var config: fakeConfig
        function text(source,args) { return I18n.format(source,args); }
    }
    Catalog { id: themeController; services: fakeServices; active: false }
    QtObject {
        id: fake
        property var entries: scene.fixtures
        property var installed: []
        property bool loading: false
        property bool busy: false
        property bool offline: false
        property string problem: ""
        property string pendingSave: themeController.pendingSave
        property var undoLook: themeController.undoLook
        property int inspections: 0
        property int installs: 0
        function inspect(entry,done) {
            inspections++;
            const manifest = entry.kind === 'theme' ? {schemaVersion:1,id:entry.id,name:entry.name,theme:{appearance:'dark',accent:'#A695BD'}} : {id:entry.id,version:'0.1.0',apiVersion:1,allowedSlots:["sidebar-left"],pentads:["left-menu"],tool:{execution:"network"},requires:[{command:"yt-dlp",package:"yt-dlp"},{command:"ffmpeg",package:"ffmpeg"},{command:"gallery-dl",package:"gallery-dl",optional:true}]};
            done({ok:true,entry,manifest,lines:[{source:"Widgets run as code with your user rights. They are not sandboxed."}],programs:{"yt-dlp":false,"ffmpeg":true,"gallery-dl":false}});
        }
        function install(candidate,done) { installs++; installed = [Object.assign({}, candidate.entry,{document:candidate.manifest})]; done({ok:true}); }
        function applyTheme(document) { themeController.applyTheme(document); }
        function undo() { themeController.undo(); }
        function remove(entry,done) { installed=installed.filter(it=>it.id!==entry.id); done({ok:true}); }
    }
    Flickable {
        anchors.fill: parent; anchors.margins: 16; contentHeight: store.implicitHeight; clip: true
        SettingsCatalog { id: store; width: parent.width; height: implicitHeight; services: fakeServices; backend: fake }
    }
}
