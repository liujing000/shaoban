"""Authenticated worklog endpoints; no user-supplied identity is trusted."""
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from app.data_access import current_user, NotFound
from . import service

router = APIRouter(prefix='/api/worklog')


def call(fn, *args, **kwargs):
    try:
        return {'status': 'worklog', 'data': fn(current_user(), *args, **kwargs)}
    except NotFound:
        raise HTTPException(404, '找不到这条工作记录或日报') from None
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from None


class UserBody(BaseModel):
    model_config = ConfigDict(extra='forbid')
    user_id: str = ''  # Verified/injected by SessionIdentityMiddleware.


class Entry(UserBody):
    project: str = Field(min_length=1, max_length=120)
    content: str = Field(min_length=1, max_length=1200)
    category: str = 'progress'
    work_date: str = ''


class Edit(UserBody):
    version: int = Field(ge=1, strict=True)
    project: str | None = None
    content: str | None = None
    category: str | None = None
    work_date: str | None = None


class ReportRequest(UserBody):
    day: str = ''
    project: str = ''


@router.get('/entries')
def entries(day: str = '', project: str = ''):
    return call(service.entries, day, project)


@router.post('/entries')
def record(body: Entry):
    return call(service.record, **body.model_dump(exclude={'user_id'}))


@router.patch('/entries/{entry_id}')
def edit(entry_id: int, body: Edit):
    return call(service.edit, entry_id, **body.model_dump(exclude_unset=True, exclude={'user_id'}))


@router.get('/reports')
def reports(day: str = ''):
    return call(service.reports, day)


@router.post('/reports')
def create_report(body: ReportRequest):
    return call(service.create_report, **body.model_dump(exclude={'user_id'}))


@router.get('/reports/{report_id}')
def get_report(report_id: str):
    return call(service.get_report, report_id)


@router.post('/schedule')
def propose_schedule():
    return call(service.propose_schedule)
