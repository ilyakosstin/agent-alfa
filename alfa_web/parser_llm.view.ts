namespace $.$$ {

	export class $bog_agentalfa_alfa_web_parser_llm extends $.$bog_agentalfa_alfa_web_parser_llm {

		usage() {
			return this.api().llm_usage( this.days() )
		}

		override spent() {
			return $bog_agentalfa_alfa_web_parser_format_rub( this.usage().spent_today_rub )
		}

		override remaining() {
			return $bog_agentalfa_alfa_web_parser_format_rub( this.usage().remaining_today_rub )
		}

		override budget() {
			return `из ${ $bog_agentalfa_alfa_web_parser_format_rub( this.usage().daily_budget_rub ) } в день`
		}

		override budget_portion() {
			const usage = this.usage()
			return usage.daily_budget_rub > 0 ? Math.min( 1, usage.spent_today_rub / usage.daily_budget_rub ) : 0
		}

		override calls_title() {
			return `Вызовов за ${ this.days() } дн.`
		}

		override calls() {
			return $bog_agentalfa_alfa_web_parser_format_int( this.usage().by_day.reduce( ( sum, day )=> sum + day.calls, 0 ) )
		}

		override cost_y() {
			return this.usage().by_day.map( day => day.cost_rub )
		}

		override day_labels() {
			return this.usage().by_day.map( day => $bog_agentalfa_alfa_web_parser_format_day( day.day ) )
		}

		@ $mol_mem
		override day_records() {
			return Object.fromEntries( this.usage().by_day.map( day => [ day.day, {
				'День': day.day,
				'Вызовы': $bog_agentalfa_alfa_web_parser_format_int( day.calls ),
				'Токены вход': $bog_agentalfa_alfa_web_parser_format_int( day.tokens_in ),
				'Токены выход': $bog_agentalfa_alfa_web_parser_format_int( day.tokens_out ),
				'Стоимость': $bog_agentalfa_alfa_web_parser_format_rub( day.cost_rub ),
			} ] ) )
		}

		@ $mol_mem
		override stage_records() {
			return Object.fromEntries( this.usage().by_stage.map( stage => [ stage.stage, {
				'Стадия': stage.stage,
				'Вызовы': $bog_agentalfa_alfa_web_parser_format_int( stage.calls ),
				'Токены вход': $bog_agentalfa_alfa_web_parser_format_int( stage.tokens_in ),
				'Токены выход': $bog_agentalfa_alfa_web_parser_format_int( stage.tokens_out ),
				'Стоимость': $bog_agentalfa_alfa_web_parser_format_rub( stage.cost_rub ),
			} ] ) )
		}

		@ $mol_mem
		override model_records() {
			return Object.fromEntries( this.usage().by_model.map( model => [ model.model, {
				'Модель': model.model,
				'Роль': model.model_role,
				'Вызовы': $bog_agentalfa_alfa_web_parser_format_int( model.calls ),
				'Стоимость': $bog_agentalfa_alfa_web_parser_format_rub( model.cost_rub ),
			} ] ) )
		}

		@ $mol_mem
		override error_records() {
			return Object.fromEntries( this.usage().recent_errors.map( ( error, index )=> [ index, {
				'Время': $bog_agentalfa_alfa_web_parser_format_datetime( error.ts ),
				'Стадия': error.stage,
				'Статья': error.article_id ?? '—',
				'Модель': error.model,
				'Ошибка': error.error,
			} ] ) )
		}

	}

}
