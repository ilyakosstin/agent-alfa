namespace $ {

	export const $bog_agentalfa_panel_rating_tiers: Record< string, [ string, string ] > = {
		critical: [ 'критично', 'warn' ],
		shown: [ 'показывать', 'co' ],
		below_floor: [ 'ниже порога', '' ],
		below_pre: [ 'отсеяно до ИИ', '' ],
	}

	export const $bog_agentalfa_panel_rating_directions: Record< string, [ string, string ] > = {
		threat: [ 'угроза', 'warn' ],
		opportunity: [ 'возможность', 'co' ],
		mixed: [ 'смешанно', 'news' ],
		neutral: [ 'нейтрально', '' ],
	}

	export const $bog_agentalfa_panel_rating_channels: Record< string, string > = {
		R_factor: 'факторы риска',
		R_ins: 'инсайты',
		R_tag: 'теги',
	}

	export const $bog_agentalfa_panel_rating_job_kinds: Record< string, string > = {
		onboard: 'анкеты → профили',
		ingest: 'статьи → сюжеты',
		analyze: 'анализ влияния',
		rate: 'оценка',
		pipeline: 'весь конвейер',
		reset: 'очистка',
	}

	export const $bog_agentalfa_panel_rating_event_kinds: Record< string, string > = {
		stage: 'этап', onboard: 'анкета', story: 'сюжет', impact: 'влияние', rate: 'оценка',
		llm: 'LLM', llm_retry: 'повтор', warning: 'внимание', error: 'ошибка', status: 'статус',
	}

	export const $bog_agentalfa_panel_rating_facets: Record< string, string > = {
		INDUSTRY: 'Отрасль', REGION: 'Регион', COUNTRY: 'Страна', COMMODITY: 'Товар', PROPERTY: 'Свойства бизнеса',
	}

	export const $bog_agentalfa_panel_rating_confidence: Record< string, [ string, string ] > = {
		high: [ 'по данным анкеты', 'co' ],
		medium: [ 'по отраслевому приору', 'news' ],
		low: [ 'оценка ИИ', 'ai' ],
	}

	export function $bog_agentalfa_panel_rating_tier( tier: string ): $bog_agentalfa_panel_doc_inline {
		const [ text, tone ] = $bog_agentalfa_panel_rating_tiers[ tier ] ?? [ tier, '' ]
		return { kind: 'tag', text, tone }
	}

	export function $bog_agentalfa_panel_rating_direction( direction?: string | null ): $bog_agentalfa_panel_doc_inline {
		if( !direction ) return { kind: 'text', text: '—', style: 'muted' }
		const [ text, tone ] = $bog_agentalfa_panel_rating_directions[ direction ] ?? [ direction, '' ]
		return { kind: 'tag', text, tone }
	}

	export function $bog_agentalfa_panel_rating_bar_tone( tier: string ) {
		return tier === 'critical' ? 'bad' : tier === 'shown' ? 'ok' : ''
	}

	export const $bog_agentalfa_panel_rating_f2 = ( x: number | null | undefined ) => x == null ? '—' : x.toFixed( 2 )

	/** Данные рейтинга сюжетов (/api/rating): набор данных, опрос, задачи конвейера и их живой журнал. */
	export class $bog_agentalfa_panel_rating_store extends $mol_object {

		api() {
			return null as any as $bog_agentalfa_panel_api
		}

		@ $mol_mem
		ds( next?: string ) {
			return this.$.$mol_state_local.value( 'bog_agentalfa_panel_rating_ds', next ) ?? 'rating_mock'
		}

		/** Периодически обновляемый ответ API (конвейер меняет данные в фоне). */
		@ $mol_mem_key
		poll< Result = any >( path: string ): Result {
			this.$.$mol_state_time.now( 4000 )
			return this.$.$mol_fetch.json( this.api().base() + '/api' + path ) as Result
		}

		json< Result = any >( path: string ): Result {
			return this.api().json( path )
		}

		datasets() {
			return this.poll< any >( '/rating/datasets' )
		}

		dataset() {
			return this.datasets().datasets.find( ( d: any ) => d.id === this.ds() ) ?? null
		}

		resources() {
			return this.json< any >( '/rating/resources' )
		}

		companies() {
			return this.poll< any[] >( `/rating/${ this.ds() }/companies` )
		}

		@ $mol_mem_key
		last_job( ds: string, next?: string | null ) {
			return this.$.$mol_state_local.value( `bog_agentalfa_panel_rating_job_${ ds }`, next ) as string | null
		}

		start( body: Record< string, unknown > ) {
			const ds = this.ds()
			const res = this.api().post< { job_id: string } >( `/rating/${ ds }/jobs`, body )
			this.last_job( ds, res.job_id )
			return res.job_id
		}

		@ $mol_mem_key
		job_events( id: string, next?: $bog_agentalfa_panel_dto_event[] ): $bog_agentalfa_panel_dto_event[] {
			return next ?? []
		}

		@ $mol_mem_key
		job_status( id: string, next?: string ) {
			return next ?? 'running'
		}

		/** Подписка на SSE задачи; закрывается вместе с атомом. */
		@ $mol_mem_key
		job_stream( id: string ) {
			return $bog_agentalfa_panel_stream.open( `${ this.api().base() }/api/rating/jobs/${ id }/events?after=0`, event => {
				const prev = this.job_events( id )
				if( !prev.some( e => e.i === event.i ) ) this.job_events( id, [ ... prev, event ] )
				const status = event.kind === 'status' ? event.data?.status : null
				if( status && status !== 'running' ) this.job_status( id, status )
			} )
		}

	}

}
