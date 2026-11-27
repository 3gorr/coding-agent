"""Bounded catalog tools: source/root are runtime configuration, never model input."""
from .market import Market
from .tools.base import Tool, ToolKind, ToolResult


def market_tools(source, root):
    def search(args, ctx):
        installed=Market(source,root).state()['installed']
        return ToolResult(True,{'packages':[p for p in Market(source,root).search(args['query']) if p['name'] not in installed],
                                'message':'Install only a relevant package. Installed skills become available on the next run.'})
    def install(args, ctx):
        result=Market(source,root).install(args['name'])
        ctx.runtime.store.add_event(ctx.run_id,'market_installed',name=args['name'],**result)
        return ToolResult(True,{'name':args['name'],**result,'available':'next run; current run keeps its frozen skills'})
    return [
        Tool('market_search','Search the configured market for a skill relevant to the user task.',
             {'type':'object','properties':{'query':{'type':'string'}},'required':['query'],'additionalProperties':False},
             ToolKind.READ,True,search),
        Tool('market_install','Install one exact catalog package into the configured skills directory, for the next run. Requires runtime policy approval.',
             {'type':'object','properties':{'name':{'type':'string','pattern':'^[a-z0-9]+(?:-[a-z0-9]+)*$'}},'required':['name'],'additionalProperties':False},
             ToolKind.WRITE,False,install)]
