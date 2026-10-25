namespace $.$$ {

	export class $bog_agentalfa_alfa_web_pipeline_notes extends $.$bog_agentalfa_alfa_web_pipeline_notes {

		@ $mol_mem
		list() {
			return this.api().live< $bog_agentalfa_alfa_web_dto_pipeline_note[] >( '/pipeline/notifications?limit=100' )
		}

		override intro() {
			const t = this.api().pipeline_settings().settings.notify_threshold
			return `Уведомление создаётся, когда оценка важности сюжета для компании S ≥ ${ t } (порог — в настройках). Обновлённый сюжет уведомляет повторно.`
		}

		override empty_text() {
			return 'Уведомлений пока нет.'
		}

		override read_enabled() {
			return this.list().some( note => !note.read )
		}

		override read_all() {
			$mol_wire_async( this ).mark()
		}

		mark() {
			this.api().post( '/pipeline/notifications/read', {} )
			this.api().refresh( '/pipeline/notifications?limit=100' )
			this.api().refresh( '/pipeline/status' )
		}

		@ $mol_mem
		override list_rows() {
			return this.list().map( note => this.Row( note.id ) )
		}

		note( id: number ) {
			return this.list().find( note => note.id === id )!
		}

		override row_arg( id: number ) {
			return { pitem: String( this.note( id ).item_id ) }
		}

		override row_title( id: number ) {
			const n = this.note( id )
			return `${ n.read ? '' : '🔔 ' }${ n.title }`
		}

		override row_meta( id: number ) {
			const n = this.note( id )
			return `${ $bog_agentalfa_alfa_web_date( n.ts ) } · ${ this.api().company_name( n.company_id ) } · S ${ n.S.toFixed( 2 ) }`
		}

		override row_reason( id: number ) {
			return this.note( id ).reason
		}

	}

}
