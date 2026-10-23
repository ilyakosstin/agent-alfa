namespace $ {

	export type $bog_agentalfa_panel_dto_origin = 'news_fact' | 'alfa_view' | 'company_data' | 'model_inference'

	export type $bog_agentalfa_panel_dto_claim = {
		text: string
		origin: $bog_agentalfa_panel_dto_origin
		refs: string[]
		quote?: string | null
		reasoning?: string | null
	}

	export type $bog_agentalfa_panel_dto_insight = {
		sources: string[]
		title: string
		what_happened: $bog_agentalfa_panel_dto_claim[]
		why_it_matters: $bog_agentalfa_panel_dto_claim[]
		consequences: $bog_agentalfa_panel_dto_claim[]
		actions: string[]
		bank_view: $bog_agentalfa_panel_dto_claim[]
		no_bank_view: boolean
		basis: string[]
		importance: number
		importance_breakdown: Record< string, number >
	}

	export type $bog_agentalfa_panel_dto_digest = {
		company_id: string
		user_role?: string | null
		question?: string | null
		generated_at?: string | null
		items: $bog_agentalfa_panel_dto_insight[]
		considered_but_skipped: { source: string, reason: string }[]
		data_gaps: string[]
		disclaimer: string
	}

	export type $bog_agentalfa_panel_dto_answer = { text: string, claims: $bog_agentalfa_panel_dto_claim[] }

	export type $bog_agentalfa_panel_dto_chat_entry = {
		ts: string
		question: string
		answer: $bog_agentalfa_panel_dto_answer
		fragment?: string
	}

	export type $bog_agentalfa_panel_dto_user = { user_id: string, name: string, role: string }

	export type $bog_agentalfa_panel_dto_company_row = {
		id: string
		name: string
		okved: string
		size: string
		revenue_mln_rub: number
		client_type: string
		products: string[]
		drivers: string[]
		users: $bog_agentalfa_panel_dto_user[]
	}

	export type $bog_agentalfa_panel_dto_company = {
		name: string
		users: $bog_agentalfa_panel_dto_user[]
		narrative: string
		facts: { id: string, statement: string, reasoning?: string, kind: string, confidence: number, basis: string[] }[]
		tags: unknown
		counterparties: unknown
		raw: { row: Record< string, unknown >, dictionary?: Record< string, string > }
	}

	export type $bog_agentalfa_panel_dto_meta = {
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

	export type $bog_agentalfa_panel_dto_run_settings = {
		news_source?: string | null
		max_tokens?: number | null
		max_tool_calls?: number | null
		max_requests?: number | null
		alfa_source?: string | null
		model_id?: string | null
	}

	export type $bog_agentalfa_panel_dto_run_meta = {
		run_id: string
		company_id: string
		role?: string | null
		question?: string | null
		view?: string
		stub?: boolean | null
		created_at?: string
		status?: string
		settings?: $bog_agentalfa_panel_dto_run_settings
	}

	export type $bog_agentalfa_panel_dto_partial = {
		error: string
		draft: $bog_agentalfa_panel_dto_digest | null
		draft_errors: string[]
		raw_output: string | null
		sources: { ref: string, title: string, source: string, published_at: string, read: boolean }[]
		usage: { tool_calls: number, output_retries: number }
	}

	export type $bog_agentalfa_panel_dto_run_detail = {
		run: $bog_agentalfa_panel_dto_run_meta
		status: string
		digest: $bog_agentalfa_panel_dto_digest | null
		partial: $bog_agentalfa_panel_dto_partial | null
		usage: Record< string, number > | null
		chat: $bog_agentalfa_panel_dto_chat_entry[]
		busy: boolean
		files: string[]
		events_total: number
	}

	export type $bog_agentalfa_panel_dto_event = {
		i: number
		ts: string
		kind: string
		level: string
		msg: string
		data?: any
	}

}
