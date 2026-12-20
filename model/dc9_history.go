package model

// DC9HistoryRow is the append-only compatibility envelope for frozen DC9
// tables that do not have a current New API runtime model. The migration
// adapter writes only redacted, allow-listed fields into SourceRow. Keeping the
// source table/key/hash tuple as the primary key makes replays idempotent and
// prevents a later freeze from overwriting an earlier historical fact.
type DC9HistoryRow struct {
	SourceTable    string `json:"source_table" gorm:"primaryKey;size:128"`
	SourceKey      string `json:"source_key" gorm:"primaryKey;size:255"`
	RowSHA256      string `json:"row_sha256" gorm:"primaryKey;size:64"`
	SourceRow      string `json:"source_row" gorm:"type:text;not null"`
	SnapshotSHA256 string `json:"snapshot_sha256" gorm:"size:64;default:''"`
}

func (DC9HistoryRow) TableName() string { return "realyu_dc9_history_rows" }
