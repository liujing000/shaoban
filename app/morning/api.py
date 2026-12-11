from fastapi import APIRouter,HTTPException
from pydantic import Field
from app.worklog.api import UserBody
from app.data_access import current_user,NotFound
from app.agent.execution import receipt,save_receipt
from . import service
router=APIRouter(prefix='/api/morning')

def call(fn,*args,**kw):
    uid=current_user()
    try:
        data=fn(uid,*args,**kw)
        pending=data.get('needs_selection') or data.get('proposal') if isinstance(data,dict) else False
        outcome=receipt('needs_input' if isinstance(data,dict) and data.get('needs_selection') else 'awaiting_confirmation' if pending else 'succeeded')
        if fn in (service.generate,service.save_settings,service.propose_schedule):save_receipt(uid,'','morning',outcome)
        return {'status':'morning','data':data,'execution':outcome}
    except NotFound:raise HTTPException(404,'找不到这份晨报') from None
    except ValueError as exc:raise HTTPException(422,str(exc)) from None
class Settings(UserBody):
    version:int=Field(ge=0,strict=True)
    city:str=Field(min_length=1,max_length=100)
    region:str=Field(default='',max_length=100)
    country_code:str=Field(default='',max_length=2)
    location_id:int=Field(default=0,ge=0,strict=True)
@router.get('/settings')
def settings():return call(service.settings)
@router.put('/settings')
def save(body:Settings):return call(service.save_settings,**body.model_dump(exclude={'user_id'}))
@router.get('/briefs')
def history():return call(service.history)
@router.get('/briefs/{brief_id}')
def detail(brief_id:str):return call(service.get_brief,brief_id)
@router.post('/generate')
def generate(body:UserBody):return call(service.generate)
@router.post('/schedule')
def schedule(body:UserBody):return call(service.propose_schedule)

@router.get('/weather')
def weather():return call(service.current_weather)
