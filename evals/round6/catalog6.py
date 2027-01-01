"""Human review catalog. Only authored and tested files can enter the standalone viewer."""
from base6 import *
import studies5,preferences6

def catalog():
    data={}
    def section(keys,labels,folder,group):
        for k in keys:
            label=labels[k]
            file=folder/(k+('.svelte' if label['component'] else '.html'))
            require(k not in data and file.is_file() and not file.is_symlink(),k)
            data[k]=dict(**label,folder=str(folder.relative_to(ROOT)),group=group,checksum=filehash(file))
    for module,folder,title in [(studies5,PREV/'studies','In V4 · Supervised examples'),
                                (preferences6,HERE/'pairs','Candidate · Preference examples')]:
        section(module.ART,{k:module.make(k)[2] for k in module.ART},folder,title)
    for name,field,directory,file,group in [('repairs','repairs',PREV,'repairs','Previous panel · Authored fixes'),
                                           ('followup','fixes',HERE,'followup','Fresh panel · Authored fixes')]:
        index=read(REPORT/(name+'.json'))[field]
        keys=[k for k,item in index.items() if item['track'] in ('3d','motion','layout','svelte')]
        section(keys,read(directory/'private.json'),HERE/file,group)
    require(len(data)==42,'missing study')
    return data


if __name__=='__main__':print(json.dumps(catalog()))
