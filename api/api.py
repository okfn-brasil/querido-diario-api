from enum import Enum, unique
from datetime import date, datetime
from typing import Dict, List, Optional

from fastapi import FastAPI, Query, Path, Response, Security, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from gazettes import GazetteAccessInterface, GazetteRequest
from cities import CityAccessInterface
from suggestions import Suggestion, SuggestionServiceInterface
from companies import InvalidCNPJException, CompaniesAccessInterface
from config.config import load_configuration
from themed_excerpts import ThemedExcerptAccessInterface, ThemedExcerptAccessInterface
from themed_excerpts.themed_excerpt_access import ThemedExcerptRequest
from aggregates import AggregatesAccessInterface
from scraper import InvalidTerritoryIDException, ScraperAccessInterface

from api.auth import validate_api_key

config = load_configuration()

app = FastAPI(
    title="Querido Diário",
    description="API to access the gazettes from all Brazilian cities",
    version="0.19.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=config.cors_allow_origins,
    allow_credentials=config.cors_allow_credentials,
    allow_methods=config.cors_allow_methods,
    allow_headers=config.cors_allow_headers,
)


@app.get("/health", tags=["Health"])
async def health_check():
    """
    Health check endpoint for monitoring and load balancers.
    Returns 200 OK when the service is healthy.
    """
    return JSONResponse(
        status_code=200,
        content={
            "status": "healthy",
            "service": "querido-diario-api",
            # Todo: Retrieve from a central place
            "version": "0.19.0",
        },
    )


class GazetteItem(BaseModel):
    territory_id: str
    date: date
    scraped_at: datetime
    url: str
    territory_name: str
    state_code: str
    excerpts: List[str]
    edition: Optional[str]
    is_extra_edition: Optional[bool]
    txt_url: Optional[str]


class GazetteSearchResponse(BaseModel):
    total_gazettes: int
    gazettes: List[GazetteItem]


class ThemedExcerptItem(BaseModel):
    territory_id: str
    date: date
    scraped_at: datetime
    url: str
    territory_name: str
    state_code: str
    excerpt: str
    subthemes: List[str]
    entities: Optional[List[str]]
    edition: Optional[str]
    is_extra_edition: Optional[bool]
    txt_url: Optional[str]


class ThemedExcerptSearchResponse(BaseModel):
    total_excerpts: int
    excerpts: List[ThemedExcerptItem]


class ThemesSearchResponse(BaseModel):
    themes: List[str]


class SubthemesSearchResponse(BaseModel):
    subthemes: List[str]


class Entity(BaseModel):
    entity_type: str
    entity_type_description: str
    entities: List[str]


class EntitiesSearchResponse(BaseModel):
    entities: List[Entity]


class Aggregates(BaseModel):
    territory_id: str
    state_code: str
    file_path: str
    year: str
    last_updated: datetime
    hash_info: str
    file_size_mb: str


class AggregatesSearchResponse(BaseModel):
    aggregates: List[Aggregates]


@unique
class CityLevel(str, Enum):
    ALL = ""
    ZERO = "0"
    ONE = "1"
    TWO = "2"
    THREE = "3"


class City(BaseModel):
    territory_id: str
    territory_name: str
    state_code: str
    publication_urls: Optional[List[str]]
    level: CityLevel
    availability_date: str


class CitiesSearchResponse(BaseModel):
    cities: List[City]


class CitySearchResponse(BaseModel):
    city: City


@unique
class SortBy(str, Enum):
    RELEVANCE = "relevance"
    DESCENDING_DATE = "descending_date"
    ASCENDING_DATE = "ascending_date"


class HTTPExceptionMessage(BaseModel):
    detail: str


class CreateSuggestionBody(BaseModel):
    email_address: str = Field(
        title="Email address", description="Email address who is sending email"
    )
    name: str = Field(
        title="Name",
        description="Name who is sending email",
    )
    content: str = Field(
        title="Email content",
        description="Email content with suggestion",
    )


class CreatedSuggestionResponse(BaseModel):
    status: str


class Company(BaseModel):
    cnpj_basico: str
    cnpj_ordem: str
    cnpj_dv: str
    cnpj_completo: str
    cnpj_completo_apenas_numeros: str
    identificador_matriz_filial: Optional[str]
    nome_fantasia: Optional[str]
    situacao_cadastral: Optional[str]
    data_situacao_cadastral: Optional[str]
    motivo_situacao_cadastral: Optional[str]
    nome_cidade_exterior: Optional[str]
    data_inicio_atividade: Optional[str]
    cnae_fiscal_secundario: Optional[str]
    tipo_logradouro: Optional[str]
    logradouro: Optional[str]
    numero: Optional[str]
    complemento: Optional[str]
    bairro: Optional[str]
    cep: Optional[str]
    uf: Optional[str]
    ddd_telefone_1: Optional[str]
    ddd_telefone_2: Optional[str]
    ddd_telefone_fax: Optional[str]
    correio_eletronico: Optional[str]
    situacao_especial: Optional[str]
    data_situacao_especial: Optional[str]
    pais: Optional[str]
    municipio: Optional[str]
    razao_social: Optional[str]
    natureza_juridica: Optional[str]
    qualificacao_do_responsavel: Optional[str]
    capital_social: Optional[str]
    porte: Optional[str]
    ente_federativo_responsavel: Optional[str]
    opcao_pelo_simples: Optional[str]
    data_opcao_pelo_simples: Optional[str]
    data_exclusao_pelo_simples: Optional[str]
    opcao_pelo_mei: Optional[str]
    data_opcao_pelo_mei: Optional[str]
    data_exclusao_pelo_mei: Optional[str]
    cnae: Optional[str]


class CompanySearchResponse(BaseModel):
    cnpj_info: Company


class Partner(BaseModel):
    cnpj_basico: str
    cnpj_ordem: str
    cnpj_dv: str
    cnpj_completo: str
    cnpj_completo_apenas_numeros: str
    identificador_socio: Optional[str]
    razao_social: Optional[str]
    cnpj_cpf_socio: Optional[str]
    qualificacao_socio: Optional[str]
    data_entrada_sociedade: Optional[str]
    pais_socio_estrangeiro: Optional[str]
    numero_cpf_representante_legal: Optional[str]
    nome_representante_legal: Optional[str]
    qualificacao_representante_legal: Optional[str]
    faixa_etaria: Optional[str]


class PartnersSearchResponse(BaseModel):
    total_partners: int
    partners: List[Partner]


class SpiderItem(BaseModel):
    spider_name: str
    date_from: Optional[date] = None
    date_to: Optional[date] = None


class SpidersSearchResponse(BaseModel):
    total_spiders: int
    spiders: List[SpiderItem]


class ScrapedGazetteBody(BaseModel):
    territory_id: str = Field(
        ...,
        min_length=7,
        max_length=7,
        pattern=r"^\d{7}$",
        title="Territory ID",
        description="City's 7-digit IBGE ID.",
    )
    date: date
    scraped_at: datetime = Field(
        title="Scraped at", description="Datetime when the gazette was scraped."
    )
    file_path: str = Field(
        title="File path", description="Path of the gazette file in the storage."
    )
    file_url: str = Field(
        title="File URL", description="Original URL of the gazette file."
    )
    file_checksum: str = Field(
        title="File checksum", description="Checksum of the gazette file."
    )
    edition_number: Optional[str] = Field(
        None, title="Edition number", description="Gazette's edition number."
    )
    is_extra_edition: Optional[bool] = Field(
        None,
        title="Is extra edition",
        description="Whether the gazette is an extra edition.",
    )
    power: Optional[str] = Field(
        None,
        title="Power",
        description="Government power of the gazette (e.g. executive, legislative).",
    )
    source_text: Optional[str] = Field(
        None,
        title="Source text",
        description="Gazette's text content (usually empty; filled later by the data processing).",
    )


class CreatedScrapedGazetteResponse(BaseModel):
    status: str
    gazette_id: Optional[int] = None


class JobStatsBody(BaseModel):
    spider_name: str = Field(
        title="Spider name", description="Name of the spider that ran the job."
    )
    job_id: Optional[str] = Field(
        None, title="Job ID", description="Identifier of the scraping job."
    )
    stats: Dict = Field(
        title="Job stats", description="JSON with the stats of the scraping job."
    )


class CreatedJobStatsResponse(BaseModel):
    status: str
    job_stats_id: int


class JobStatsItem(BaseModel):
    id: int
    spider_name: str
    job_id: Optional[str] = None
    stats: Dict
    created_at: datetime


class JobStatsSearchResponse(BaseModel):
    total_stats: int
    job_stats: List[JobStatsItem]


class SpiderSyncItem(BaseModel):
    spider_name: str
    territory_id: str
    date_from: date


class SpiderSyncBody(BaseModel):
    spiders: List[SpiderSyncItem]


class SpiderSyncResponse(BaseModel):
    synced: int


class SpiderStatusBody(BaseModel):
    enabled: bool = Field(
        title="Enabled", description="Whether the spider should run when scheduled."
    )


class SpiderStatusResponse(BaseModel):
    spider_name: str
    enabled: bool


def remove_empty_values(values: List[str]) -> List[str]:
    """
    Remove empty (or whitespace-only) items from a list query parameter.

    Clients such as the Swagger UI send `?territory_ids=` when an item is
    added but left blank, which FastAPI parses as `[""]`. Without this
    cleanup the empty string becomes a real filter and the search returns
    no results instead of searching in all cities.
    """
    return [value for value in values if value.strip()]


@app.get(
    "/gazettes",
    response_model=GazetteSearchResponse,
    name="Search for content in gazettes",
    description="Search for content in published gazettes from available cities. Each search result is an individual gazette.",
    response_model_exclude_unset=True,
    response_model_exclude_none=True,
)
async def get_gazettes(
    territory_ids: List[str] = Query(
        [],
        description="Search in gazettes published by cities with the given 7-digit IBGE IDs (an empty field searches in all available cities).",
    ),
    published_since: date = Query(
        None,
        description="Search in gazettes published on given date or after (format: YYYY-MM-DD).",
    ),
    published_until: date = Query(
        None,
        description="Search in gazettes published on given date or before (format: YYYY-MM-DD).",
    ),
    scraped_since: datetime = Query(
        None,
        description="Search in gazettes scraped on given datetime or after (format: YYYY-MM-DDTHH:MM:SS).",
    ),
    scraped_until: datetime = Query(
        None,
        description="Search in gazettes scraped on given datetime or before (format: YYYY-MM-DDTHH:MM:SS).",
    ),
    querystring: str = Query(
        "",
        description='Search in gazettes using OpenSearch\'s "simple query string syntax" (an empty field returns no excerpts, only the results metadata).',
    ),
    excerpt_size: int = Query(
        500,
        description="Maximum number of characters that an excerpt should display (use with caution).",
    ),
    number_of_excerpts: int = Query(
        1,
        description="Maximum number of excerpts of a gazette to be returned (use with caution).",
    ),
    pre_tags: List[str] = Query(
        [""],
        description="List of strings (usually HTML tags) to be inserted before the text which matches the query in the excerpts.",
    ),
    post_tags: List[str] = Query(
        [""],
        description="List of strings (usually HTML tags) to be inserted after the text which matches the query in the excerpts.",
    ),
    size: int = Query(
        10,
        description="Maximum number of results to be returned in the response (use with caution).",
    ),
    offset: int = Query(
        default=0,
        description="Number of search results to be skipped in the response.",
    ),
    sort_by: SortBy = Query(
        SortBy.RELEVANCE,
        description="How to sort the search results.",
    ),
):
    gazette_request = GazetteRequest(
        territory_ids=remove_empty_values(territory_ids),
        published_since=published_since,
        published_until=published_until,
        scraped_since=scraped_since,
        scraped_until=scraped_until,
        querystring=querystring,
        excerpt_size=excerpt_size,
        number_of_excerpts=number_of_excerpts,
        pre_tags=pre_tags,
        post_tags=post_tags,
        size=size,
        offset=offset,
        sort_by=sort_by.value,
    )
    gazettes_count, gazettes = app.gazettes.get_gazettes(gazette_request)
    return {
        "total_gazettes": gazettes_count,
        "gazettes": gazettes,
    }


@app.get(
    "/gazettes/by_theme/{theme}",
    response_model=ThemedExcerptSearchResponse,
    name="Search for content in gazette excerpts associated with a theme",
    description="Search for content in excerpts from available cities that are related to an available theme. Each search result is an excerpt from a gazette.",
    response_model_exclude_unset=True,
    response_model_exclude_none=True,
    responses={
        404: {"model": HTTPExceptionMessage, "description": "Theme not found."},
    },
)
async def get_themed_excerpts(
    theme: str = Path(
        ...,
        description="Search in excerpts from gazettes that are associated to the given theme.",
    ),
    entities: List[str] = Query(
        [],
        description="Search in excerpts which contains any of the given entities (entities are theme-specific).",
    ),
    subthemes: List[str] = Query(
        [],
        description="Search in excerpts which contains any of the given subthemes (subthemes are theme-specific).",
    ),
    territory_ids: List[str] = Query(
        [],
        description="Search in excerpts from gazettes published by cities with the given 7-digit IBGE IDs (an empty field searches in all available cities).",
    ),
    published_since: date = Query(
        None,
        description="Search in excerpts from gazettes published on given date or after (format: YYYY-MM-DD).",
    ),
    published_until: date = Query(
        None,
        description="Search in excerpts from gazettes published on given date or before (format: YYYY-MM-DD).",
    ),
    scraped_since: datetime = Query(
        None,
        description="Search in excerpts from gazettes scraped on given datetime or after (format: YYYY-MM-DDTHH:MM:SS).",
    ),
    scraped_until: datetime = Query(
        None,
        description="Search in excerpts from gazettes scraped on given datetime or before (format: YYYY-MM-DDTHH:MM:SS).",
    ),
    querystring: str = Query(
        "",
        description='Search in excerpts using OpenSearch\'s "simple query string syntax".',
    ),
    pre_tags: List[str] = Query(
        [""],
        description="List of strings (usually HTML tags) to be inserted before the text which matches the query in the excerpts.",
    ),
    post_tags: List[str] = Query(
        [""],
        description="List of strings (usually HTML tags) to be inserted after the text which matches the query in the excerpts.",
    ),
    size: int = Query(
        10,
        description="Maximum number of results to be returned in the response (use with caution).",
    ),
    offset: int = Query(
        default=0,
        description="Number of search results to be skipped in the response.",
    ),
    sort_by: SortBy = Query(
        SortBy.RELEVANCE,
        description="How to sort the search results.",
    ),
):
    themed_excerpt_request = ThemedExcerptRequest(
        theme=theme,
        entities=remove_empty_values(entities),
        subthemes=remove_empty_values(subthemes),
        territory_ids=remove_empty_values(territory_ids),
        published_since=published_since,
        published_until=published_until,
        scraped_since=scraped_since,
        scraped_until=scraped_until,
        querystring=querystring,
        pre_tags=pre_tags,
        post_tags=post_tags,
        size=size,
        offset=offset,
        sort_by=sort_by.value,
    )
    try:
        excerpts_count, excerpts = app.themed_excerpts.get_themed_excerpts(
            themed_excerpt_request
        )
    except Exception as exc:
        return JSONResponse(status_code=404, content={"detail": str(exc)})

    return {
        "total_excerpts": excerpts_count,
        "excerpts": excerpts,
    }


@app.get(
    "/gazettes/by_theme/themes/",
    response_model=ThemesSearchResponse,
    name="Get all available themes",
    description="Get all available themes that can be used to search in gazettes by theme.",
    response_model_exclude_unset=True,
    response_model_exclude_none=True,
)
async def get_available_themes():
    themes = app.themed_excerpts.get_available_themes()
    return {"themes": themes}


@app.get(
    "/gazettes/by_theme/subthemes/{theme}",
    response_model=SubthemesSearchResponse,
    name="Get all available subthemes of a theme",
    description="Get all available subthemes of a theme that can be used to search in gazettes by theme and further filtering by subthemes.",
    responses={
        404: {"model": HTTPExceptionMessage, "description": "Theme not found."},
    },
    response_model_exclude_unset=True,
    response_model_exclude_none=True,
)
async def get_available_subthemes(
    theme: str = Path(
        ...,
        description="Theme that can be used to search in gazettes by theme.",
    ),
):
    subthemes = app.themed_excerpts.get_available_subthemes(theme)
    if subthemes is None:
        return JSONResponse(status_code=404, content={"detail": "Theme not found."})
    return {"subthemes": subthemes}


@app.get(
    "/gazettes/by_theme/entities/{theme}",
    response_model=EntitiesSearchResponse,
    name="Get all available entities of a theme",
    description="Get all available entities of a theme that can be used to search in gazettes by theme and further filtering by entities.",
    responses={
        404: {"model": HTTPExceptionMessage, "description": "Theme not found."},
    },
    response_model_exclude_unset=True,
    response_model_exclude_none=True,
)
async def get_available_entities(
    theme: str = Path(
        ...,
        description="Theme that can be used to search in gazettes by theme.",
    ),
):
    entities = app.themed_excerpts.get_available_entities(theme)
    if entities is None:
        return JSONResponse(status_code=404, content={"detail": "Theme not found."})
    return {"entities": entities}


@app.get(
    "/cities",
    response_model=CitiesSearchResponse,
    name="Search for cities by name.",
    description="Search for cities with a name similar to the city_name query.",
    response_model_exclude_unset=True,
    response_model_exclude_none=True,
)
async def get_cities(
    city_name: Optional[str] = Query(
        "",
        description="Search for cities with a similar name (empty field returns all cities).",
    ),
    levels: Optional[List[CityLevel]] = Query(
        [CityLevel.ALL],
        description="Search for cities within the same openness level (empty field returns from all levels)",
    ),
):
    cities = app.cities.get_cities(city_name, levels)
    return {"cities": cities}


@app.get(
    "/cities/{territory_id}",
    response_model=CitySearchResponse,
    name="Get city by IBGE ID",
    description="Get general info from specific city with 7-digit IBGE ID.",
    response_model_exclude_unset=True,
    response_model_exclude_none=True,
    responses={404: {"model": HTTPExceptionMessage, "description": "City not found"}},
)
async def get_city(
    territory_id: str = Path(..., description="City's 7-digit IBGE ID.")
):
    city_info = app.cities.get_city(territory_id)
    if city_info is None:
        return JSONResponse(status_code=404, content={"detail": "City not found."})
    return {"city": city_info}


@app.post(
    "/suggestions",
    response_model=CreatedSuggestionResponse,
    name="Send a suggestion",
    description="Send a suggestion to the project",
    response_model_exclude_unset=True,
    response_model_exclude_none=True,
)
async def add_suggestion(response: Response, body: CreateSuggestionBody):
    suggestion = Suggestion(
        email_address=body.email_address,
        name=body.name,
        content=body.content,
    )
    suggestion_sent = app.suggestion_service.add_suggestion(suggestion)
    response.status_code = (
        status.HTTP_200_OK if suggestion_sent.success else status.HTTP_400_BAD_REQUEST
    )
    return {"status": suggestion_sent.status}


@app.get(
    "/company/info/{cnpj:path}",
    response_model=CompanySearchResponse,
    name="Get company info by CNPJ number",
    description="Get info from specific company by its CNPJ number.",
    responses={
        404: {"model": HTTPExceptionMessage, "description": "Company not found."},
        400: {"model": HTTPExceptionMessage, "description": "CNPJ is not valid."},
    },
)
async def get_company(
    cnpj: str = Path(
        ..., description="Company's CNPJ number (may include non-digit characters)."
    )
):
    try:
        company_info = app.companies.get_company(cnpj)
    except InvalidCNPJException as exc:
        return JSONResponse(status_code=400, content={"detail": str(exc)})

    if company_info is None:
        return JSONResponse(status_code=404, content={"detail": "Company not found."})

    return {"cnpj_info": company_info}


@app.get(
    "/company/partners/{cnpj:path}",
    response_model=PartnersSearchResponse,
    name="Get company partners infos by CNPJ number",
    description="Get info of partners of a company by its CNPJ number.",
    responses={
        400: {"model": HTTPExceptionMessage, "description": "CNPJ is not valid."},
    },
)
async def get_partners(
    cnpj: str = Path(
        ..., description="Company's CNPJ number (may include non-digit characters)."
    )
):
    try:
        total_partners, partners = app.companies.get_partners(cnpj)
    except InvalidCNPJException as exc:
        return JSONResponse(status_code=400, content={"detail": str(exc)})

    return {"total_partners": total_partners, "partners": partners}


@app.get(
    "/aggregates/{state_code}",
    name="Get aggregated data files by state code and optionally territory ID",
    response_model=AggregatesSearchResponse,
    description="Get information about a aggregate by state code and territory ID.",
    responses={
        404: {
            "model": HTTPExceptionMessage,
            "description": "State and/or city not found.",
        },
    },
)
async def get_aggregates(
    territory_id: Optional[str] = Query(None, description="City's 7-digit IBGE ID."),
    state_code: str = Path(..., description="City's state code."),
):

    aggregates = app.aggregates.get_aggregates(territory_id, state_code.upper())

    if not aggregates:
        return JSONResponse(
            status_code=404,
            content={"detail": "No aggregate file was found for the data reported."},
        )

    return JSONResponse(
        status_code=200,
        content={
            "state_code": state_code.upper(),
            "territory_id": territory_id,
            "aggregates": aggregates,
        },
    )


@app.get(
    "/scraper/spiders",
    response_model=SpidersSearchResponse,
    name="List enabled spiders",
    description="List the spiders enabled to run, optionally filtered by the scraping date range.",
    dependencies=[Security(validate_api_key)],
    tags=["Scraper (internal)"],
    responses={
        401: {"model": HTTPExceptionMessage, "description": "Missing API Key."},
        403: {"model": HTTPExceptionMessage, "description": "Invalid API Key."},
        503: {
            "model": HTTPExceptionMessage,
            "description": "Scraper API is not configured.",
        },
    },
)
async def get_scraper_spiders(
    start_date: Optional[date] = Query(
        None,
        description="Only return spiders which scrape gazettes published since the given date (format: YYYY-MM-DD).",
    ),
    end_date: Optional[date] = Query(
        None,
        description="Only return spiders which scrape gazettes published until the given date (format: YYYY-MM-DD).",
    ),
):
    spiders = app.scraper.get_enabled_spiders(start_date, end_date)
    return {
        "total_spiders": len(spiders),
        "spiders": spiders,
    }


@app.post(
    "/scraper/gazettes",
    response_model=CreatedScrapedGazetteResponse,
    status_code=status.HTTP_201_CREATED,
    name="Persist a scraped gazette",
    description="Persist the metadata of a scraped gazette. The operation is idempotent: posting the same gazette again returns a duplicate status instead of creating a new entry.",
    response_model_exclude_none=True,
    dependencies=[Security(validate_api_key)],
    tags=["Scraper (internal)"],
    responses={
        200: {
            "model": CreatedScrapedGazetteResponse,
            "description": "Gazette already exists (duplicate).",
        },
        401: {"model": HTTPExceptionMessage, "description": "Missing API Key."},
        403: {"model": HTTPExceptionMessage, "description": "Invalid API Key."},
        404: {"model": HTTPExceptionMessage, "description": "Territory not found."},
        503: {
            "model": HTTPExceptionMessage,
            "description": "Scraper API is not configured.",
        },
    },
)
async def create_scraped_gazette(response: Response, body: ScrapedGazetteBody):
    try:
        gazette_id = app.scraper.create_gazette(body.model_dump())
    except InvalidTerritoryIDException as exc:
        return JSONResponse(status_code=404, content={"detail": str(exc)})

    if gazette_id is None:
        response.status_code = status.HTTP_200_OK
        return {"status": "duplicate"}

    return {"status": "created", "gazette_id": gazette_id}


@app.post(
    "/scraper/job-stats",
    response_model=CreatedJobStatsResponse,
    status_code=status.HTTP_201_CREATED,
    name="Persist the stats of a scraping job",
    description="Persist the stats collected at the end of a scraping job.",
    dependencies=[Security(validate_api_key)],
    tags=["Scraper (internal)"],
    responses={
        401: {"model": HTTPExceptionMessage, "description": "Missing API Key."},
        403: {"model": HTTPExceptionMessage, "description": "Invalid API Key."},
        503: {
            "model": HTTPExceptionMessage,
            "description": "Scraper API is not configured.",
        },
    },
)
async def create_scraper_job_stats(body: JobStatsBody):
    job_stats_id = app.scraper.create_job_stats(
        body.spider_name, body.job_id, body.stats
    )
    return {"status": "created", "job_stats_id": job_stats_id}


@app.get(
    "/scraper/job-stats",
    response_model=JobStatsSearchResponse,
    name="Get the stats of scraping jobs",
    description="Get the stats of scraping jobs, optionally filtered by spider name and datetime.",
    dependencies=[Security(validate_api_key)],
    tags=["Scraper (internal)"],
    responses={
        401: {"model": HTTPExceptionMessage, "description": "Missing API Key."},
        403: {"model": HTTPExceptionMessage, "description": "Invalid API Key."},
        503: {
            "model": HTTPExceptionMessage,
            "description": "Scraper API is not configured.",
        },
    },
)
async def get_scraper_job_stats(
    spider: Optional[str] = Query(
        None,
        description="Only return stats of jobs run by the spider with the given name.",
    ),
    since: Optional[datetime] = Query(
        None,
        description="Only return stats of jobs created on the given datetime or after (format: YYYY-MM-DDTHH:MM:SS).",
    ),
    limit: int = Query(
        100,
        ge=1,
        le=1000,
        description="Maximum number of records to return (default: 100, max: 1000).",
    ),
):
    job_stats = app.scraper.get_job_stats(spider, since, limit)
    return {
        "total_stats": len(job_stats),
        "job_stats": job_stats,
    }


@app.post(
    "/scraper/spiders/sync",
    response_model=SpiderSyncResponse,
    status_code=status.HTTP_200_OK,
    name="Sync spiders",
    description="Register new or modified spiders and their territory mapping. Run after deploying new spiders.",
    dependencies=[Security(validate_api_key)],
    tags=["Scraper (internal)"],
    responses={
        401: {"model": HTTPExceptionMessage, "description": "Missing API Key."},
        403: {"model": HTTPExceptionMessage, "description": "Invalid API Key."},
        503: {
            "model": HTTPExceptionMessage,
            "description": "Scraper API is not configured.",
        },
    },
)
async def sync_scraper_spiders(body: SpiderSyncBody):
    spiders = [(s.spider_name, s.territory_id, s.date_from) for s in body.spiders]
    synced = app.scraper.sync_spiders(spiders)
    return {"synced": synced}


@app.patch(
    "/scraper/spiders/{spider_name}",
    response_model=SpiderStatusResponse,
    name="Enable or disable a spider",
    description="Enable or disable a spider, controlling whether it is scheduled to run.",
    dependencies=[Security(validate_api_key)],
    tags=["Scraper (internal)"],
    responses={
        401: {"model": HTTPExceptionMessage, "description": "Missing API Key."},
        403: {"model": HTTPExceptionMessage, "description": "Invalid API Key."},
        404: {"model": HTTPExceptionMessage, "description": "Spider not found."},
        503: {
            "model": HTTPExceptionMessage,
            "description": "Scraper API is not configured.",
        },
    },
)
async def set_scraper_spider_status(spider_name: str, body: SpiderStatusBody):
    found = app.scraper.set_spider_enabled(spider_name, body.enabled)
    if not found:
        return JSONResponse(
            status_code=404,
            content={"detail": f'Spider "{spider_name}" does not exist.'},
        )
    return {"spider_name": spider_name, "enabled": body.enabled}


def configure_api_app(
    gazettes: GazetteAccessInterface,
    themed_excerpts: ThemedExcerptAccessInterface,
    cities: CityAccessInterface,
    suggestion_service: SuggestionServiceInterface,
    companies: CompaniesAccessInterface,
    aggregates: AggregatesAccessInterface,
    scraper: ScraperAccessInterface,
    api_root_path=None,
):
    if not isinstance(gazettes, GazetteAccessInterface):
        raise Exception(
            "Only GazetteAccessInterface object are accepted for gazettes parameter"
        )
    if not isinstance(themed_excerpts, ThemedExcerptAccessInterface):
        raise Exception(
            "Only ThemedExcerptAccessInterface object are accepted for themed_excerpts parameter"
        )
    if not isinstance(cities, CityAccessInterface):
        raise Exception(
            "Only CityAccessInterface object are accepted for cities parameter"
        )
    if not isinstance(suggestion_service, SuggestionServiceInterface):
        raise Exception(
            "Only SuggestionServiceInterface object are accepted for suggestion_service parameter"
        )
    if not isinstance(companies, CompaniesAccessInterface):
        raise Exception(
            "Only CompaniesAccessInterface object are accepted for companies parameter"
        )
    if not isinstance(aggregates, AggregatesAccessInterface):
        raise Exception(
            "Only AggregatesAccessInterface object are accepted for aggregates parameter"
        )
    if not isinstance(scraper, ScraperAccessInterface):
        raise Exception(
            "Only ScraperAccessInterface object are accepted for scraper parameter"
        )
    if api_root_path is not None and type(api_root_path) != str:
        raise Exception("Invalid api_root_path")
    app.gazettes = gazettes
    app.themed_excerpts = themed_excerpts
    app.cities = cities
    app.suggestion_service = suggestion_service
    app.companies = companies
    app.aggregates = aggregates
    app.scraper = scraper
    app.root_path = api_root_path
