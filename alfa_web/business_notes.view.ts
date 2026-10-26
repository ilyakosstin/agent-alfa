namespace $.$$ {

	// колокольчик в правом нижнем углу: число непрочитанных уведомлений; по клику — список (значок, описание, ссылка на разбор)
	export class $bog_agentalfa_alfa_web_business_notes extends $.$bog_agentalfa_alfa_web_business_notes {

		@ $mol_mem
		shown( next?: string ) {
			return next ?? ''
		}

		// панель закрывается сама, как только пользователь перешёл на другую страницу
		override opened() {
			return !!this.shown() && this.shown() === this.$.$mol_state_arg.href()
		}

		override parts() {
			return [ this.Bell(), ... this.opened() ? [ this.Panel() ] : [] ]
		}

		override bell_count() {
			const unread = this.client().unread()
			return unread ? String( unread ) : ''
		}

		override bell_click() {
			if( this.opened() ) return this.close()
			this.shown( this.$.$mol_state_arg.href() )
			this.client().seen( this.client().notifications().map( n => n.id ) )
		}

		override close() {
			this.shown( '' )
		}

		// уведомления, по которым анализ уже есть в подборке
		entries() {
			const items = this.client().items()
			return this.client().notifications().map( note => ( { note, index: items.findIndex( item => item.story_id === note.story_id ) } ) ).filter( x => x.index >= 0 )
		}

		override note_rows() {
			return this.entries().map( x => this.Row( x.note.id ) )
		}

		entry( id: number ) {
			return this.entries().find( x => x.note.id === id )!
		}

		override card_index( id: number ) {
			return this.entry( id ).index
		}

		override row_text( id: number ) {
			return this.entry( id ).note.text
		}

	}

}
