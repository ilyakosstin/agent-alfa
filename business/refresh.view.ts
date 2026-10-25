namespace $.$$ {

	export class $bog_agentalfa_business_refresh extends $.$bog_agentalfa_business_refresh {

		override sub() {
			return [
				this.Start(),
				... this.client().busy( 'refresh' ) ? [ this.Progress() ] : [],
				... this.error() ? [ this.Error() ] : [],
			]
		}

		override start_title() {
			return this.client().busy( 'refresh' ) ? 'Агент анализирует новости… (обычно 2–4 мин)' : 'Обновить подборку'
		}

		override start_enabled() {
			return !this.client().pending()
		}

		override start() {
			$mol_wire_async( this.client() ).refresh()
		}

		override progress_uri() {
			const run = this.client().pending()?.run ?? ''
			return `${ this.client().panel_uri() }#!section=runs/run=${ run }`
		}

		override error() {
			this.client().pending_watch()
			return this.client().pending_error()
		}

	}

}
