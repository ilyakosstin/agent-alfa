namespace $ {

	export type $bog_agentalfa_alfa_web_dto_origin = 'news_fact' | 'alfa_view' | 'company_data' | 'model_inference'

	export type $bog_agentalfa_alfa_web_dto_claim = {
		text: string
		origin: $bog_agentalfa_alfa_web_dto_origin
		refs: string[]
		quote?: string | null
		reasoning?: string | null
		bank_facts?: { text: string, ref: string, quote: string }[]
	}

	export type $bog_agentalfa_alfa_web_dto_insight = {
		sources: string[]
		title: string
		what_happened: $bog_agentalfa_alfa_web_dto_claim[]
		why_it_matters: $bog_agentalfa_alfa_web_dto_claim[]
		consequences: $bog_agentalfa_alfa_web_dto_claim[]
		actions: string[]
		bank_view: $bog_agentalfa_alfa_web_dto_claim[]
		no_bank_view: boolean
		basis: string[]
		importance: number
		importance_breakdown: Record< string, number >
	}

	export type $bog_agentalfa_alfa_web_dto_digest = {
		company_id: string
		user_role?: string | null
		question?: string | null
		generated_at?: string | null
		items: $bog_agentalfa_alfa_web_dto_insight[]
		considered_but_skipped: { source: string, reason: string }[]
		data_gaps: string[]
		disclaimer: string
	}

	export type $bog_agentalfa_alfa_web_dto_answer = { text: string, claims: $bog_agentalfa_alfa_web_dto_claim[] }

	export type $bog_agentalfa_alfa_web_dto_chat_entry = {
		ts: string
		question: string
		answer: $bog_agentalfa_alfa_web_dto_answer
		fragment?: string
	}

	export type $bog_agentalfa_alfa_web_dto_user = { user_id: string, name: string, role: string }

	export type $bog_agentalfa_alfa_web_dto_company_row = {
		id: string
		name: string
		okved: string
		size: string
		revenue_mln_rub: number
		client_type: string
		products: string[]
		drivers: string[]
		users: $bog_agentalfa_alfa_web_dto_user[]
	}

	export type $bog_agentalfa_alfa_web_dto_company = {
		name: string
		users: $bog_agentalfa_alfa_web_dto_user[]
		narrative: string
		facts: { id: string, statement: string, reasoning?: string, kind: string, confidence: number, basis: string[] }[]
		tags: unknown
		counterparties: unknown
		raw: { row: Record< string, unknown >, dictionary?: Record< string, string > }
	}

	export type $bog_agentalfa_alfa_web_dto_meta = {
		roles: string[]
		views: string[]
		default_view: string
		llm_configured: boolean
		now: string
		settings: {
			max_tokens: number | null
			max_tool_calls: number
			max_requests: number
			alfa_source: string
			model_id: string
		}
		news: { default: string, host: string, port: number, up: boolean }
		real_alfa_available: boolean
		rag_available: boolean
		taxonomy: {
			macro_factors: { code: string, description: string }[]
			okved_sections: { code: string, description: string }[]
		}
	}

	export type $bog_agentalfa_alfa_web_dto_run_settings = {
		news_source?: string | null
		max_tokens?: number | null
		max_tool_calls?: number | null
		max_requests?: number | null
		alfa_source?: string | null
		model_id?: string | null
	}

	export type $bog_agentalfa_alfa_web_dto_run_meta = {
		run_id: string
		company_id: string
		role?: string | null
		question?: string | null
		view?: string
		stub?: boolean | null
		created_at?: string
		status?: string
		settings?: $bog_agentalfa_alfa_web_dto_run_settings
	}

	export type $bog_agentalfa_alfa_web_dto_partial = {
		error: string
		draft: $bog_agentalfa_alfa_web_dto_digest | null
		draft_errors: string[]
		raw_output: string | null
		sources: { ref: string, title: string, source: string, published_at: string, read: boolean }[]
		usage: { tool_calls: number, output_retries: number }
	}

	export type $bog_agentalfa_alfa_web_dto_run_detail = {
		run: $bog_agentalfa_alfa_web_dto_run_meta
		status: string
		digest: $bog_agentalfa_alfa_web_dto_digest | null
		partial: $bog_agentalfa_alfa_web_dto_partial | null
		usage: Record< string, number > | null
		chat: $bog_agentalfa_alfa_web_dto_chat_entry[]
		busy: boolean
		files: string[]
		events_total: number
	}

	export type $bog_agentalfa_alfa_web_dto_event = {
		i: number
		ts: string
		kind: string
		level: string
		msg: string
		data?: any
	}

	export type $bog_agentalfa_alfa_web_dto_pipeline_cycle = {
		id: number
		started: string
		finished: string | null
		trigger: string
		status: string
		summary: {
			stages?: Record< string, any >
			companies?: string[]
			timings?: Record< string, number >
			duration_sec?: number
			error?: string
		}
	}

	export type $bog_agentalfa_alfa_web_dto_pipeline_status = {
		enabled: boolean
		state: 'running' | 'idle' | 'disabled'
		cycle: { id: number, trigger: string, stage: string, company: string | null, started: string, progress: { stage?: string, done?: number, total?: number } } | null
		next_run_at: string | null
		last_cycle: $bog_agentalfa_alfa_web_dto_pipeline_cycle | null
		items: Record< string, number >
		unread_notifications: number
		llm_configured: boolean
		quick_agent: string
		triage_llm: string
		spent_today_rub: number
		dataset: string
		cancel_requested: boolean
	}

	export type $bog_agentalfa_alfa_web_dto_pipeline_settings = {
		settings: Record< string, any >
		defaults: Record< string, any >
		stages: string[]
		overridden: boolean
	}

	export type $bog_agentalfa_alfa_web_dto_pipeline_company = {
		id: string
		name: string
		in_scope: boolean
		items: Record< string, number >
		top_S: number
		unread: number
	}

	export type $bog_agentalfa_alfa_web_dto_pipeline_event = {
		id: number
		cycle_id: number | null
		ts: string
		stage: string
		level: string
		company_id: string | null
		kind: string
		msg: string
		data: any
	}

	export type $bog_agentalfa_alfa_web_dto_pipeline_item_row = {
		id: number
		company_id: string
		story_id: string
		title: string
		lead: string
		S: number
		S_pre: number
		tier: string
		direction: string | null
		status: string
		attempts: number
		note: string | null
		quick_run_id: string | null
		quick_at: string | null
		deep_run_id: string | null
		notified: boolean
		first_seen: string
		updated: string
		story_updated: string
		missing: string[]
		missing_titles: string[]
		has_quick: boolean
		drivers: string[]
	}

	export type $bog_agentalfa_alfa_web_dto_pipeline_item = $bog_agentalfa_alfa_web_dto_pipeline_item_row & {
		view: {
			lead: string
			tier: string
			S: number
			S_pre: number
			direction: string | null
			direction_note: string
			channels: Record< string, number >
			certainty: string | null
			n_outlets: number
			event_type: string
			drivers: { factor: string, name: string, shock_level: number, dep_level: number, why: string, direction: string | null, company_basis: string[], quote: string }[]
			tags_matched: string[]
			insights: { content: string, grade: number | null, action: string, conditions: string }[]
			article_refs: string[]
			flags: string[]
			llm_checked: boolean
		}
		quick: $bog_agentalfa_alfa_web_dto_insight | null
		deep: $bog_agentalfa_alfa_web_dto_insight | null
	}

	export type $bog_agentalfa_alfa_web_dto_pipeline_note = {
		id: number
		company_id: string
		item_id: number
		ts: string
		S: number
		title: string
		reason: string
		read: number
	}

}
