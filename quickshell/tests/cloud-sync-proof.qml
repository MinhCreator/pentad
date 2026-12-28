import QtQuick
import QtQml
import qs.theme
import qs.components
import qs.services
import qs.features.settings
import "../logic/config.mjs" as Config
import "../logic/i18n.mjs" as I18n
Rectangle {
    id: scene
    width:760;height:1000;color:Theme.tokens.surface
    property string catalogJson:'{}'
    property var calls:[]
    property alias config: fakeConfig
    property bool failure:false
    property bool localPair:false
    property int remoteRevision:0
    property bool cloudConflict:false
    QtObject {
        id: fakeConfig
        property var documents: ({theme:Config.parseDocument('theme',JSON.stringify(Config.defaults.theme)).value,layout:Config.parseDocument('layout',JSON.stringify(Config.defaults.layout)).value})
        property var revisions: ({theme:'T',layout:'L'})
        property var documentStates: ({theme:{kind:'ready'},layout:{kind:'ready'}})
        property var writing: ({})
        property int serial:0
        signal commandFinished(string id,var result)
        function save(name,value,rev,meta){const id='mock-'+(++serial);Qt.callLater(()=>{if(rev!==revisions[name]){commandFinished(id,{ok:false,reason:'conflict'});return;}documents=Object.assign({},documents,{[name]:value});revisions=Object.assign({},revisions,{[name]:id});commandFinished(id,{ok:true,revision:id});});return id;}
    }
    QtObject {id: registry;property var catalog:JSON.parse(scene.catalogJson)}
    QtObject {
        id: fakeServices
        property bool preview:false
        property bool safeMode:false
        property var config:fakeConfig
        property var plugins:registry
        property var desktopSetup:setup
        property var cloudSync:cloud
        function text(source,args){return I18n.format(source,args);}
    }
    DesktopSetup {id:setup;services:fakeServices}
    CloudSync {
        id:cloud;services:fakeServices
        transport: function(payload,done){
            scene.calls=scene.calls.concat([payload.operation]);let response;
            if(payload.operation==='init'){scene.localPair=true;}
            if(payload.operation==='push'){
                if(payload.file.name!=="Synced desktop"||payload.file.theme.accent!=="#869677")scene.failure=true;
                scene.remoteRevision++;
            }
            if(payload.operation==='delete'||payload.operation==='forget'){scene.localPair=false;scene.remoteRevision=0;}
            response={ok:true,cryptoAvailable:true,paired:scene.localPair,requiresPull:false,revision:scene.localPair?scene.remoteRevision:null};
            if(payload.operation==='pull'){
                if(scene.cloudConflict)response={ok:false,reason:'conflict'};
                else { const f=setup.exportFile('Synced desktop').file;f.theme.accent='#648AA6';f.theme.appearance='light';f.layout.barEdge='bottom';response.file=f; }
            }
            if(payload.operation==='export-recovery')response.path='~/pentad-cloud-recovery-private.json';
            Qt.callLater(()=>done(JSON.stringify(response)));
        }
    }
    Flickable {
        anchors.fill:parent;anchors.margins:16;contentHeight:body.implicitHeight;clip:true
        Column {id:body;width:parent.width;spacing:16
            SettingsCloudSync {width:parent.width;services:fakeServices}
            SettingsDesktopShare {width:parent.width;services:fakeServices}
        }
    }
}
