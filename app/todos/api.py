from fastapi import APIRouter, HTTPException
from pydantic import Field, StrictBool
from app.worklog.api import UserBody
from app.data_access import current_user, NotFound
from . import service
router=APIRouter(prefix='/api/todos')

def call(fn,*args,**kwargs):
    try:
        data=fn(current_user(),*args,**kwargs)
        from app.agent.execution import receipt
        from app.data_access.execution_receipts import add
        outcome=receipt('succeeded')
        try:
            if fn not in (service.listing,service.history): add(current_user(),'', 'todos',outcome)
        except Exception: pass
        return {'status':'todos','data':data,'execution':outcome}
    except NotFound: raise HTTPException(404,'找不到这条待办') from None
    except ValueError as exc: raise HTTPException(422,str(exc)) from None

class Create(UserBody):
    title:str=Field(min_length=1,max_length=256)
    project:str=Field(default='',max_length=120)
    due_text:str=Field(default='',max_length=200)
    request_id:str=Field(default='',max_length=128)
class Edit(UserBody):
    version:int=Field(ge=1,strict=True)
    title:str|None=None
    project:str|None=None
    due_text:str|None=None
    status:str|None=None
class Link(UserBody):
    version:int=Field(ge=1,strict=True)
    confirmed:StrictBool

@router.get('')
def listing(view:str='open',project:str=''): return call(service.listing,view,project)
@router.post('')
def create(body:Create): return call(service.create,**body.model_dump(exclude={'user_id'}))
@router.patch('/{tid}')
def edit(tid:int,body:Edit): return call(service.change,tid,**body.model_dump(exclude={'user_id'},exclude_unset=True))
@router.post('/{tid}/worklog')
def link(tid:int,body:Link): return call(service.link_worklog,tid,**body.model_dump(exclude={'user_id'}))
@router.get('/{tid}/history')
def history(tid:int): return call(service.history,tid)
